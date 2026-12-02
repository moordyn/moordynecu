/* GF01 R7 generic CAN link: persistent mode, hardware filtered, host-driven.
 * Portable: all controller access goes through one SPI exchange callback,
 * so the same code runs on the AVR and against the MCP2515 simulator.
 *
 * Design rules (from R6 hardware evidence):
 *  - Registers are verified against their IMPLEMENTED bits only. MCP2515
 *    RXMnSIDL bits 4:2 and RXFnSIDL bits 4,2 always read 0 (DS20001801).
 *  - Filters, masks and bit timing are written once per OPEN, never per frame.
 *  - No mode switching per frame. Mode changes only on OPEN/CLOSE.
 *  - Transmit only allow-listed standard identifiers, only when opened in
 *    normal or loopback mode. Listen-only can never transmit or ACK.
 *  - ECU protocol logic (ISO-TP, KWP2000, CCP) lives on the host.
 */
#ifndef GF01_CAN_LINK_H
#define GF01_CAN_LINK_H
#include <stdint.h>
#include <stddef.h>

typedef int (*gf_exchange)(void *, const uint8_t *, uint8_t *, size_t);
typedef uint16_t (*gf_clock)(void); /* 921600 Hz free-running 16-bit counter */

#define CL_CAP 8u            /* ISO-TP burst headroom between host polls */
#define CL_TICKS_MS 922u     /* timer ticks per millisecond */
#define CL_TX_TIMEOUT (25u*CL_TICKS_MS)
#define CL_MODE_TIMEOUT (20u*CL_TICKS_MS)

enum { CL_CLOSED=0, CL_LISTEN=1, CL_NORMAL=2, CL_LOOPBACK=3 };
enum { CL_OK=0, CL_REFUSED=1, CL_SPI=2, CL_TIMEOUT=3, CL_TXERR=4, CL_VERIFY=5 };

struct cl_frame { uint16_t id; uint8_t dlc, data[8]; }; /* id bit15 ext, bit14 rtr */
struct can_link {
    gf_exchange spi; void *ctx; gf_clock clock;
    struct cl_frame q[CL_CAP];
    uint8_t head, count, state, fault, eflg;
    uint8_t hw_overflow, sw_overflow;   /* per-open, saturating, reported in RECV */
    uint32_t hw_total, sw_total, io_errors;
};

static int cl_io(struct can_link *l,const uint8_t *tx,uint8_t *rx,uint8_t n){
    if(l->spi(l->ctx,tx,rx,n)==0)return 0;
    if(l->io_errors!=UINT32_MAX)l->io_errors++;
    l->fault=1;return -1;
}
static int cl_read(struct can_link *l,uint8_t a,uint8_t *v){
    uint8_t tx[3]={3,a,0},rx[3];
    if(cl_io(l,tx,rx,3))return -1;
    *v=rx[2];return 0;
}
static int cl_modify(struct can_link *l,uint8_t a,uint8_t mask,uint8_t v){
    uint8_t tx[4]={5,a,mask,v},rx[4];
    return cl_io(l,tx,rx,4);
}
/* Write, then verify only the bits the silicon implements. */
static int cl_write(struct can_link *l,uint8_t a,uint8_t v,uint8_t implemented){
    uint8_t tx[3]={2,a,v},rx[3],c;
    if(cl_io(l,tx,rx,3)||cl_read(l,a,&c))return -1;
    return ((c^v)&implemented)?-1:0;
}
static int cl_mode(struct can_link *l,uint8_t opmode){
    if(cl_modify(l,0x0f,0xe8,opmode))return -1;   /* REQOP, OSM=0 */
    uint16_t start=l->clock();uint8_t v;
    do{
        if(cl_read(l,0x0e,&v))return -1;
        if((v&0xe0)==opmode)return 0;
    }while((uint16_t)(l->clock()-start)<CL_MODE_TIMEOUT);
    return -1;
}
/* Abort any pending transmission and confirm TXREQ is clear. */
static int cl_abort(struct can_link *l){
    uint8_t v;
    if(cl_read(l,0x30,&v))return -1;
    if(!(v&8))return 0;
    if(cl_modify(l,0x0f,0x10,0x10))return -1;
    uint16_t start=l->clock();int r=-1;
    do{
        if(cl_read(l,0x30,&v))return -1;
        if(!(v&8)){r=0;break;}
    }while((uint16_t)(l->clock()-start)<CL_MODE_TIMEOUT);
    if(cl_modify(l,0x0f,0x10,0))return -1;
    return r;
}
static int cl_tx_allowed(uint16_t id){
    return id==0x7e0||id==0x7df||id==0x6a0;
}
static void cl_flush(struct can_link *l){l->head=l->count=0;}

/* Close: abort TX, configuration mode, empty queue. Safe in any state. */
static uint8_t cl_close(struct can_link *l){
    uint8_t st=CL_OK;
    l->state=CL_CLOSED;cl_flush(l);
    if(cl_abort(l)||cl_mode(l,0x80)){l->fault=1;st=CL_SPI;}
    return st;
}

/* Open: p[0]=mode (1 listen,2 normal,3 loopback), p[1..2]=rx id LE,
 * p[3..4]=rx mask LE (0 = accept all standard and extended), p[7]=0x5a
 * required for normal mode. Fixed 500 kbit/s at 16 MHz: CNF1 00, CNF2 AC,
 * CNF3 03 (16 TQ, 75 % sample point), as used by every verified build. */
static uint8_t cl_open(struct can_link *l,const uint8_t *p){
    uint16_t id=(uint16_t)(p[1]|(p[2]<<8)),mask=(uint16_t)(p[3]|(p[4]<<8));
    uint8_t mode=p[0];
    if(l->fault||mode<1||mode>3||id>0x7ff||mask>0x7ff||p[5]||p[6]
       ||(mode==CL_NORMAL&&p[7]!=0x5a)||(mode!=CL_NORMAL&&p[7]))return CL_REFUSED;
    if(cl_close(l))return CL_SPI;
    uint8_t ok=!cl_write(l,0x2a,0x00,0xff)&&!cl_write(l,0x29,0xac,0xff)&&!cl_write(l,0x28,0x03,0xc7);
    for(uint8_t m=0;ok&&m<2;m++){
        uint8_t b=(uint8_t)(0x20+4*m);
        ok=!cl_write(l,b,(uint8_t)(mask>>3),0xff)&&!cl_write(l,(uint8_t)(b+1),(uint8_t)(mask<<5),0xe3)
         &&!cl_write(l,(uint8_t)(b+2),0,0xff)&&!cl_write(l,(uint8_t)(b+3),0,0xff);
    }
    for(uint8_t f=0;ok&&f<6;f++){
        uint8_t b=(uint8_t)(f<3?4*f:4*f+4);
        ok=!cl_write(l,b,(uint8_t)(id>>3),0xff)&&!cl_write(l,(uint8_t)(b+1),(uint8_t)(id<<5),0xeb)
         &&!cl_write(l,(uint8_t)(b+2),0,0xff)&&!cl_write(l,(uint8_t)(b+3),0,0xff);
    }
    /* A zero mask means "everything": receive-any so extended frames are kept too. */
    uint8_t rxm=mask?0x00:0x60;
    ok=ok&&!cl_write(l,0x60,(uint8_t)(rxm|4),0x64)&&!cl_write(l,0x70,rxm,0x60)
       &&!cl_write(l,0x2b,0,0xff)&&!cl_write(l,0x2c,0,0xff)&&!cl_modify(l,0x2d,0xc0,0);
    if(!ok){if(!l->fault)cl_close(l);return l->fault?CL_SPI:CL_VERIFY;}
    l->hw_overflow=l->sw_overflow=0;l->eflg=0;
    if(cl_mode(l,mode==CL_LISTEN?0x60:mode==CL_NORMAL?0x00:0x40)){cl_close(l);return l->fault?CL_SPI:CL_TIMEOUT;}
    l->state=mode;
    return CL_OK;
}

static int cl_take(struct can_link *l,uint8_t buffer){
    uint8_t tx[14]={0},rx[14];
    tx[0]=buffer?0x94:0x90;          /* READ RX BUFFER clears RXnIF on CS release */
    if(cl_io(l,tx,rx,14))return -1;
    const uint8_t *r=rx+1;
    if(l->count==CL_CAP){
        if(l->sw_overflow!=0xff)l->sw_overflow++;
        if(l->sw_total!=UINT32_MAX)l->sw_total++;
        return 0;                     /* frame dropped, reported to host */
    }
    struct cl_frame *f=&l->q[(uint8_t)(l->head+l->count)%CL_CAP];
    uint16_t id=(uint16_t)((r[0]<<3)|(r[1]>>5));
    uint8_t ext=(r[1]&8)!=0,rtr=ext?(r[4]&0x40):(r[1]&0x10);
    f->id=(uint16_t)(id|(ext?0x8000u:0)|(rtr?0x4000u:0));
    f->dlc=r[4]&15;
    for(uint8_t i=0;i<8;i++)f->data[i]=r[5+i];
    l->count++;
    return 0;
}
/* Drain both hardware buffers in arrival order (RXB0 first, rollover to RXB1). */
static int cl_poll(struct can_link *l){
    if(l->state==CL_CLOSED||l->fault)return 0;
    uint8_t tx[4]={3,0x2c,0,0},rx[4];
    if(cl_io(l,tx,rx,4))return -1;
    uint8_t flags=rx[2]&3;l->eflg|=rx[3];
    if(rx[3]&0xc0){
        if(l->hw_overflow!=0xff)l->hw_overflow++;
        if(l->hw_total!=UINT32_MAX)l->hw_total++;
        if(cl_modify(l,0x2d,0xc0,0))return -1;
    }
    if(flags&1){
        if(cl_take(l,0)||cl_io(l,tx,rx,4))return -1;
        flags=rx[2]&3;
    }
    if(flags&2&&cl_take(l,1))return -1;
    return 0;
}

/* Send one classic standard frame from TXB0 with automatic retransmission.
 * p[0..1] id LE, p[2] dlc (0..8), p[3..10] data. out: 6 status bytes. */
static uint8_t cl_send(struct can_link *l,const uint8_t *p,uint8_t *out){
    uint16_t id=(uint16_t)(p[0]|(p[1]<<8));uint8_t dlc=p[2],v=0,st;
    if(l->fault)return CL_SPI;
    if((l->state!=CL_NORMAL&&l->state!=CL_LOOPBACK)||!cl_tx_allowed(id)||dlc>8)return CL_REFUSED;
    if(cl_read(l,0x30,&v))return CL_SPI;
    if(v&8)return CL_REFUSED;                       /* previous frame still pending */
    uint8_t tx[14]={0x40,(uint8_t)(id>>3),(uint8_t)(id<<5),0,0,dlc},rx[14];
    for(uint8_t i=0;i<8;i++)tx[6+i]=p[3+i];
    if(cl_modify(l,0x2c,0xa4,0)||cl_io(l,tx,rx,14))return CL_SPI;
    tx[0]=0x81;if(cl_io(l,tx,rx,1))return CL_SPI;
    uint16_t start=l->clock();st=CL_TIMEOUT;
    do{
        if(cl_poll(l)||cl_read(l,0x30,&v))return CL_SPI; /* keep draining replies */
        if(!(v&8)){st=(v&0x70)?CL_TXERR:CL_OK;break;}
    }while((uint16_t)(l->clock()-start)<CL_TX_TIMEOUT);
    if(st==CL_TIMEOUT&&cl_abort(l))return CL_SPI;
    out[1]=v;
    if(cl_read(l,0x2d,&out[2])||cl_read(l,0x1c,&out[3])||cl_read(l,0x1d,&out[4])||cl_read(l,0x2c,&out[5]))return CL_SPI;
    return st;
}

/* RECV reply: state|fault<<7, n, remaining, hw_ovf, sw_ovf, eflg, n*11 frame bytes. */
static uint8_t cl_recv(struct can_link *l,uint8_t *out){
    if(cl_poll(l)){}                                  /* fault reported in state byte */
    uint8_t n=l->count>2?2:l->count;
    out[0]=(uint8_t)(l->state|(l->fault?0x80:0));out[1]=n;
    out[3]=l->hw_overflow;out[4]=l->sw_overflow;out[5]=l->eflg;
    uint8_t *w=out+6;
    for(uint8_t k=0;k<n;k++){
        const struct cl_frame *f=&l->q[l->head];
        *w++=(uint8_t)f->id;*w++=(uint8_t)(f->id>>8);*w++=f->dlc;
        for(uint8_t i=0;i<8;i++)*w++=f->data[i];
        l->head=(uint8_t)((l->head+1)%CL_CAP);l->count--;
    }
    out[2]=l->count;
    return (uint8_t)(6+11*n);
}
#endif
