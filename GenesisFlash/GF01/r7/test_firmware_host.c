/* Runs the real gf01_main.c (dispatch, UART ring, framing, tickets, link)
 * on the PC against the MCP2515 model, through stubbed AVR registers.
 * Exercises the exact command handling that will be flashed. Test only. */
#define SIM_ONLY
#include "test_can_link.c"
#include <setjmp.h>
#define GF01_HOST_TEST
#define main fw_main
#include "gf01_main.c"
#undef main

static uint8_t regs8[16]; static uint16_t t16;
uint8_t stub_flash[0x3c00];
static jmp_buf env;
volatile uint8_t *stub_reg(int r){
    if(r==0){regs8[0]=(uint8_t)(1u<<TXC0);   /* UDRE never set: harness drains reply buffer */
        extern void drain(void);drain();}
    return &regs8[r];
}
static unsigned long spik;static uint8_t lastspi[2];
volatile uint16_t *stub_tcnt1(void){advance(S.now+3);t16=(uint16_t)S.now;return &t16;}
void gf_spi_init(void){}
int gf_spi_exchange(void *c,const uint8_t *tx,uint8_t *rx,size_t n){(void)c;spik++;lastspi[0]=tx[0];lastspi[1]=n>1?tx[1]:0;return spi(0,tx,rx,n);}
void stub_wdt_enable(int x){if(x==WDTO_15MS)longjmp(env,2);}
void stub_boot(void){longjmp(env,3);}

/* ---- host side encoder / decoder ---- */
static uint8_t in[256];static unsigned in_n,in_i;
static uint8_t out[256];static unsigned out_n;
static uint32_t seq=0x1234;
static void request(uint8_t kind,const uint8_t *p,uint8_t n){
    uint8_t body[48]={1,kind,(uint8_t)seq,(uint8_t)(seq>>8),(uint8_t)(seq>>16),(uint8_t)(seq>>24),n};
    memcpy(body+7,p,n);uint16_t c=gf_crc(body,7u+n);body[7+n]=(uint8_t)(c>>8);body[8+n]=(uint8_t)c;
    in_n=in_i=0;in[in_n++]=0x7e;
    for(unsigned i=0;i<9u+n;i++){uint8_t b=body[i];if(b==0x7e||b==0x7d){in[in_n++]=0x7d;b^=0x20;}in[in_n++]=b;}
    in[in_n++]=0x7e;out_n=0;seq++;
}
/* Returns payload length, or -1 if no complete frame yet. */
static int reply_frame(uint8_t *kind,uint8_t *payload){
    if(out_n<2||out[out_n-1]!=0x7e)return -1;
    uint8_t b[64];unsigned n=0;
    for(unsigned i=1;i<out_n-1;i++){uint8_t x=out[i];if(x==0x7d)x=(uint8_t)(out[++i]^0x20);b[n++]=x;}
    assert(n>=9&&b[0]==1&&n==9u+b[6]);
    assert(gf_crc(b,n-2)==(uint16_t)((b[n-2]<<8)|b[n-1]));
    assert((uint32_t)(b[2]|b[3]<<8|b[4]<<16|(uint32_t)b[5]<<24)==seq-1);
    *kind=b[1];memcpy(payload,b+7,b[6]);return b[6];
}

static int step;static uint32_t token=0xa5a5beef;static unsigned polls;
static void expect(int cond,const char *what){if(!cond){printf("FAIL step %d: %s\n",step,what);exit(1);}}
static void next_request(void){
    uint8_t p[16]={0};
    switch(step){
    case 0: request(1,0,0);break;
    case 1: request(4,0,0);break;
    case 2: request(5,0,0);break;
    case 3: request(9,0,0);break;
    case 4: p[0]=60;request(10,p,2);break;
    case 5: request(3,0,0);break;                                   /* removed command */
    case 6: request(15,p,7);break;                                  /* wrong length */
    case 7: p[0]=3;p[1]=0xe0;p[2]=7;p[3]=0xff;p[4]=7;request(15,p,8);break;
    case 8: p[0]=0xe0;p[1]=7;p[2]=8;p[3]=0x7e;p[4]=0x7d;p[5]=1;p[6]=2;p[7]=3;p[8]=4;p[9]=5;p[10]=0x7e;request(17,p,11);break;
    case 9: request(18,0,0);break;
    case 10: p[0]=0x23;p[1]=1;p[2]=8;request(17,p,11);break;        /* not allow-listed */
    case 11: request(16,0,0);break;
    case 12: p[0]=2;p[1]=0xe8;p[2]=7;p[3]=0xff;p[4]=7;request(15,p,8);break; /* normal, no confirm */
    case 13: memcpy(p,&token,4);request(12,p,4);break;              /* no ticket */
    case 14: memcpy(p,&token,4);request(6,p,4);break;
    case 15: memcpy(p,&token,4);request(7,p,4);break;
    case 16: request(5,0,0);break;
    case 17: memcpy(p,&token,4);request(6,p,4);break;
    case 18: memcpy(p,&token,4);request(8,p,4);break;
    }
}
static void check_reply(uint8_t k,const uint8_t *d,int n){
    switch(step){
    case 0: expect(k==0x81&&n==5&&!memcmp(d,"GF01\x07",5),"identity");break;
    case 1: expect(k==0x84&&n==10&&d[0]==7&&d[2]==0xfb&&d[3]==0xcf&&d[4]==3,"capabilities");break;
    case 2: expect(k==0x85&&n==32&&d[2]==1&&d[3]==0,"diagnostics healthy");break;
    case 3: expect(k==0x89&&n==16&&d[0]==1&&(d[1]&0xe0)==0x80,"register snapshot");break;
    case 4: expect(k==0x8a&&n==32&&d[0]==60&&!memcmp(d+2,stub_flash+60,30),"readback");break;
    case 5: expect(k==0xff&&n==1&&d[0]==2,"command 3 unsupported");break;
    case 6: expect(k==0xff&&n==1&&d[0]==1,"length rejected");break;
    case 7: expect(k==0x8f&&d[0]==0&&d[1]==3&&opmode()==0x40,"loopback open");break;
    case 8: expect(k==0x91&&d[0]==0,"send");break;
    case 9: expect(k==0x92&&d[0]==3,"recv state");
            if(d[1]==0&&++polls<50){step--;return;}
            expect(d[1]==1&&n==17&&d[6]==0xe0&&d[7]==7&&d[8]==8&&d[9]==0x7e&&d[10]==0x7d&&d[16]==0x7e,"loopback frame with escaped bytes");break;
    case 10: expect(k==0x91&&d[0]==1,"unlisted id refused");break;
    case 11: expect(k==0x90&&d[0]==0&&d[1]==0&&opmode()==0x80,"close");break;
    case 12: expect(k==0x8f&&d[0]==1&&opmode()==0x80,"normal needs confirmation");break;
    case 13: expect(k==0xff&&d[0]==3,"handoff without ticket refused");break;
    case 14: expect(k==0x86&&!memcmp(d,&token,4),"ticket");break;
    case 15: expect(k==0x87&&d[0]==1,"controller reset");break;
    case 16: expect(k==0x85&&d[2]==1&&d[3]==0&&d[8]==1,"controller reset counted");break;
    case 17: expect(k==0x86,"ticket 2");break;
    case 18: expect(k==0x88&&d[0]==1,"watchdog reset ack");break;
    }
    step++;
}
void drain(void){while(reply_at!=reply_n)out[out_n++]=reply[reply_at++];}
void stub_wdt_reset(void){
    static unsigned long iter;if(++iter>20000000ul){printf("STUCK at step %d in=%u/%u out=%u\n",step,in_i,in_n,out_n);exit(2);}
    if(reply_at!=reply_n){while(reply_at!=reply_n)out[out_n++]=reply[reply_at++];}
    uint8_t k,d[40];int n=reply_frame(&k,d);
    if(n>=0){check_reply(k,d,n);if(step<=18)next_request();return;}
    if(in_i<in_n&&((rx_head+1u)&RX_MASK)!=rx_tail){regs8[5]=in[in_i++];regs8[0]=0;USART0_RXC_vect();}
}
int main(void){
    sim_reset();
    for(unsigned i=0;i<sizeof stub_flash;i++)stub_flash[i]=(uint8_t)(i*7+3);
    next_request();
    int r=setjmp(env);
    if(r==0)fw_main();
    if(r==2){uint8_t k,d[40];int n=reply_frame(&k,d);if(n>=0)check_reply(k,d,n);}
    expect(r==2&&step==19,"ended with watchdog reset after all steps");
    puts("PASS: gf01_main.c on host: identity, caps, diagnostics, registers, readback, rejects,");
    puts("      loopback open/send/recv with escaped bytes, allow-list, close, confirmation,");
    puts("      ticket gating, controller reset, watchdog reset path");
    return 0;
}
