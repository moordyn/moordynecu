/* Bounded listen-only sampler. Included after rx_core.c.
 * No normal mode, RTS, TX buffer writes, or ECU command handling. */
#ifndef GF01_LISTEN_SAMPLE_H
#define GF01_LISTEN_SAMPLE_H
typedef uint16_t (*gf_clock)(void);
static int sample_read(struct rx_core *r,uint8_t addr,uint8_t *value){
    uint8_t tx[3]={3,addr,0},rx[3];
    if(io(r,tx,rx,3))return -1;
    *value=rx[2];return 0;
}
static int sample_reg(struct rx_core *r,uint8_t addr,uint8_t val,uint8_t mask){
    uint8_t tx[3]={2,addr,val},rx[3],check;
    if(io(r,tx,rx,3)||sample_read(r,addr,&check))return -1;
    return (check&mask)==(val&mask)?0:-1;
}
/* Restrict requests to configuration or listen-only. Preserve clock
 * output and unrelated CANCTRL bits. Bounded readback, no blind retries. */
static int sample_mode(struct rx_core *r,uint8_t mode,gf_clock clock){
    if(mode!=0x80u&&mode!=0x60u)return -1;
    uint8_t tx[4]={5,0x0f,0xe0,mode},rx[4],v;
    if(io(r,tx,rx,4))return -1;
    uint16_t start=clock();
    for(uint8_t i=0;i<64u;i++){
        if(sample_read(r,0x0e,&v))return -1;
        if((v&0xe0u)==mode)return 0;
        if((uint16_t)(clock()-start)>=2000u)break;
    }
    return -1;
}
/* One short sample only: returns first observed batch, not a complete
 * trace. A fault permanently disables sampling until restart. */
static int listen_sample(struct rx_core *r,gf_clock clock,uint8_t *restored){
    int result=-1;uint8_t mode,flags;
    *restored=0;
    if(r->fault)return -1;
    r->head=r->count=0;
    if(sample_read(r,0x0e,&mode)||(mode&0xe0u)!=0x80u)goto cleanup;
    /* Same 500 kbit/s timing used by the previous proven reads, with
     * a 16 MHz oscillator assumption. 16 TQ, 75% sample point. */
    if(sample_reg(r,0x28,0x03,0x07)||sample_reg(r,0x29,0xac,0xff)||
       sample_reg(r,0x2a,0x00,0xff)||sample_reg(r,0x60,0x64,0x64)||
       sample_reg(r,0x70,0x60,0x60))goto cleanup;
    /* Refuse stale data; dedicated reads own receive-flag clearing. */
    if(snapshot(r,&flags)||flags)goto cleanup;
    if(sample_mode(r,0x60,clock))goto cleanup;
    uint16_t start=clock();
    for(uint16_t i=0;i<128u;i++){
        if((uint16_t)(clock()-start)>=5000u){result=0;break;}
        int n=rx_poll(r);
        if(n<0){result=-1;break;}
        if(n>0){result=1;break;}
        result=0;
    }
cleanup:
    /* A failed SPI interface can make mode restoration unconfirmable;
     * no path ever requests normal mode or initiates transmission. */
    if(sample_mode(r,0x80,clock)==0){
        *restored=1;
        if(snapshot(r,&flags))result=-1;
        /* Drain residual frames without explicitly clearing RX flags.
         * Do not add them to the sampled batch. */
        for(uint8_t i=0;result>=0&&flags&&i<2;i++){
            uint8_t tx[14]={0},rx[14];
            tx[0]=(flags&1u)?0x90u:0x94u;
            if(io(r,tx,rx,14)||snapshot(r,&flags)){result=-1;break;}
        }
        if(result>=0&&flags)result=-1;
    }else result=-1;
    if(result<0)r->fault=1;
    return result;
}
#endif
