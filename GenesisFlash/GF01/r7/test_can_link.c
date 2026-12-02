/* Host test of can_link.h against an MCP2515 behavioural model.
 * The model follows DS20001801 where R6's mock did not:
 *  - unimplemented register bits read as 0 (RXMnSIDL 4:2, RXFnSIDL 4,2, CNF3 5:3,
 *    RXB0CTRL/RXB1CTRL read-only bits, TXBnCTRL status bits)
 *  - CNF/mask/filter writes are ignored outside configuration mode
 *  - BIT MODIFY only on the documented registers, otherwise it acts as WRITE
 *  - OPMOD follows REQOP after a delay; ABAT aborts and sets ABTF
 *  - acceptance filtering, RXB0->RXB1 rollover (BUKT), RXnOVR on full buffers
 *  - loopback, normal (peer must ACK) and listen-only behaviour
 * Build: cl /std:c11 test_can_link.c  or  gcc -std=c99 test_can_link.c */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <assert.h>
#include "can_link.h"

struct bus_frame { uint32_t at, order; uint16_t id; uint8_t ext, dlc, data[8]; };
#define BUSQ 65536
static struct sim {
    uint8_t r[128];
    uint32_t now;            /* ticks */
    uint32_t mode_at;        /* when pending REQOP takes effect */
    uint32_t tx_at;          /* when pending TX completes */
    int ecu_acks;            /* a node on the bus acknowledges frames */
    int spi_fail_after;      /* -1 = never */
    struct bus_frame bus[BUSQ]; unsigned bus_n, bus_seq;  /* min-heap of scheduled frames */
    uint8_t tx_frame[13];
    unsigned tx_count, rx_delivered;
    void (*peer)(struct sim *, const uint8_t *frame13);  /* ECU behaviour */
} S;

static uint8_t opmode(void){return S.r[0x0e]&0xe0;}
static int config(void){return opmode()==0x80;}

static void schedule(uint32_t at,uint16_t id,uint8_t ext,uint8_t dlc,const uint8_t *d){
    assert(S.bus_n<BUSQ);
    struct bus_frame f={at,S.bus_seq++,id,ext,dlc,{0}};memcpy(f.data,d,8);
    unsigned i=S.bus_n++;
    while(i){unsigned p=(i-1)/2;struct bus_frame *q=&S.bus[p];
        if(q->at<f.at||(q->at==f.at&&q->order<f.order))break;S.bus[i]=*q;i=p;}
    S.bus[i]=f;
}
static int bus_pop(uint32_t now,struct bus_frame *out){
    if(!S.bus_n||S.bus[0].at>now)return 0;
    *out=S.bus[0];struct bus_frame last=S.bus[--S.bus_n];unsigned i=0;
    for(;;){unsigned c=2*i+1;if(c>=S.bus_n)break;
        if(c+1<S.bus_n&&(S.bus[c+1].at<S.bus[c].at||(S.bus[c+1].at==S.bus[c].at&&S.bus[c+1].order<S.bus[c].order)))c++;
        if(last.at<S.bus[c].at||(last.at==S.bus[c].at&&last.order<S.bus[c].order))break;
        S.bus[i]=S.bus[c];i=c;}
    if(S.bus_n)S.bus[i]=last;
    return 1;
}
static int filter_hit(uint8_t fb,uint8_t mb,uint16_t id,uint8_t ext){
    if(ext!=((S.r[fb+1]&8)!=0))return 0;           /* EXIDE selects frame type */
    uint16_t fid=(uint16_t)((S.r[fb]<<3)|(S.r[fb+1]>>5)),mid=(uint16_t)((S.r[mb]<<3)|(S.r[mb+1]>>5));
    return ((fid^id)&mid)==0;                       /* EID bits zero in these tests */
}
static void deliver(uint16_t id,uint8_t ext,uint8_t dlc,const uint8_t *d){
    if(config())return;
    uint8_t rxm0=S.r[0x60]&0x60,rxm1=S.r[0x70]&0x60,buk=S.r[0x60]&4;
    int to0=rxm0==0x60||filter_hit(0x00,0x20,id,ext)||filter_hit(0x04,0x20,id,ext);
    int to1=rxm1==0x60||filter_hit(0x08,0x24,id,ext)||filter_hit(0x10,0x24,id,ext)
          ||filter_hit(0x14,0x24,id,ext)||filter_hit(0x18,0x24,id,ext);
    int b=-1;
    if(to0){
        if(!(S.r[0x2c]&1))b=0;
        else if(buk){if(!(S.r[0x2c]&2))b=1;else{S.r[0x2d]|=0x80;return;}}
        else{S.r[0x2d]|=0x40;return;}
    }else if(to1){
        if(!(S.r[0x2c]&2))b=1;else{S.r[0x2d]|=0x80;return;}
    }else return;
    uint8_t *x=&S.r[b?0x71:0x61];
    x[0]=(uint8_t)(id>>3);x[1]=(uint8_t)((id&7)<<5)|(ext?8:0);x[2]=x[3]=0;x[4]=dlc;
    memcpy(x+5,d,8);
    S.r[0x2c]|=(uint8_t)(1u<<b);S.rx_delivered++;
}
static void advance(uint32_t to){
    while(S.now<to){
        S.now++;
        if(S.mode_at&&S.now>=S.mode_at){
            uint8_t req=S.r[0x0f]&0xe0;S.r[0x0e]=(uint8_t)((S.r[0x0e]&0x1f)|req);S.mode_at=0;
        }
        if(S.tx_at&&S.now>=S.tx_at&&(S.r[0x30]&8)){
            uint8_t m=opmode();
            if(m==0x40||(m==0x00&&S.ecu_acks)){
                S.r[0x30]&=(uint8_t)~0x78;S.r[0x2c]|=4;S.tx_count++;S.tx_at=0;
                uint16_t id=(uint16_t)((S.tx_frame[0]<<3)|(S.tx_frame[1]>>5));
                if(m==0x40)deliver(id,0,S.tx_frame[4]&15,S.tx_frame+5);
                else if(S.peer)S.peer(&S,S.tx_frame);
            }else if(m==0x00){                       /* no ACK: error, retry forever */
                S.r[0x30]|=0x10;if(S.r[0x1c]<255)S.r[0x1c]+=8;S.r[0x2d]|=0x01;
                S.tx_at=S.now+60;
            }
        }
        struct bus_frame bf;
        while(bus_pop(S.now,&bf))
            if(opmode()==0x00||opmode()==0x60)deliver(bf.id,bf.ext,bf.dlc,bf.data);
    }
}
static uint16_t clk(void){advance(S.now+3);return (uint16_t)S.now;}

static uint8_t implemented(uint8_t a){
    if(a==0x0e||a==0x1c||a==0x1d)return 0;            /* CANSTAT, TEC, REC read-only */
    if(a==0x28)return 0xc7;
    if(a==0x21||a==0x25)return 0xe3;
    if(a==0x01||a==0x05||a==0x09||a==0x11||a==0x15||a==0x19)return 0xeb;
    if(a==0x60)return 0x64;
    if(a==0x70)return 0x60;
    if(a==0x30||a==0x40||a==0x50)return 0x0b;        /* TXREQ, TXP */
    if(a==0x2d)return 0xc0;
    return 0xff;
}
static int config_only(uint8_t a){return a<0x0c||(a>=0x10&&a<0x1c)||(a>=0x20&&a<0x2b);}
static void reg_write(uint8_t a,uint8_t v,uint8_t mask){
    if((config_only(a)||(a>=0x28&&a<=0x2a))&&!config())return;
    if(a==0x2d){S.r[a]&=(uint8_t)~(mask&0xc0&~v);return;}   /* only RXnOVR clear */
    uint8_t m=mask&implemented(a);
    S.r[a]=(uint8_t)((S.r[a]&~m)|(v&m));
    if(a==0x0f){
        if(((S.r[0x0e]^v)&0xe0)&&(mask&0xe0))S.mode_at=S.now+40;
        if(S.r[0x0f]&0x10){if(S.r[0x30]&8){S.r[0x30]&=(uint8_t)~8;S.r[0x30]|=0x40;S.tx_at=0;}}
    }
}
static int bitmod_ok(uint8_t a){
    return a==0x0f||a==0x2c||a==0x2d||a==0x2b||(a>=0x28&&a<=0x2a)||a==0x30||a==0x40||a==0x50||a==0x60||a==0x70||a==0x0c||a==0x0d;
}
static int spi(void *ctx,const uint8_t *tx,uint8_t *rx,size_t n){
    (void)ctx;memset(rx,0,n);advance(S.now+1);
    if(S.spi_fail_after>=0&&S.spi_fail_after--==0)return -1;
    switch(tx[0]){
    case 0x03: for(size_t i=2;i<n;i++)rx[i]=S.r[(tx[1]+i-2)&127];return 0;
    case 0x02: for(size_t i=2;i<n;i++)reg_write((uint8_t)(tx[1]+i-2),tx[i],0xff);return 0;
    case 0x05: assert(n==4);reg_write(tx[1],tx[3],bitmod_ok(tx[1])?tx[2]:0xff);return 0;
    case 0x90: case 0x94:{
        uint8_t b=tx[0]==0x94;assert(n==14);
        memcpy(rx+1,&S.r[b?0x71:0x61],13);S.r[0x2c]&=(uint8_t)~(1u<<b);return 0;}
    case 0xc0: { uint32_t keep=S.now; memset(S.r,0,sizeof S.r); S.r[0x0e]=0x80; S.r[0x0f]=0x87; S.now=keep; S.mode_at=S.tx_at=0; return 0; }
    case 0x40: assert(n==14);assert(!(S.r[0x30]&8));memcpy(&S.r[0x31],tx+1,13);memcpy(S.tx_frame,tx+1,13);return 0;
    case 0x81:
        S.r[0x30]&=(uint8_t)~0x70;S.r[0x30]|=8;
        if(opmode()==0x60||config()){S.tx_at=0;}      /* cannot transmit */
        else S.tx_at=S.now+120;                       /* ~130 us frame at 500k */
        return 0;
    }
    assert(!"unexpected SPI instruction");return -1;
}
static void sim_reset(void){
    memset(&S,0,sizeof S);S.r[0x0e]=0x80;S.r[0x0f]=0x87;S.spi_fail_after=-1;S.ecu_acks=1;
}
static struct can_link L;
static void link_reset(void){memset(&L,0,sizeof L);L.spi=spi;L.clock=clk;}

static uint8_t open_link(uint8_t mode,uint16_t id,uint16_t mask){
    uint8_t p[8]={mode,(uint8_t)id,(uint8_t)(id>>8),(uint8_t)mask,(uint8_t)(mask>>8),0,0,(uint8_t)(mode==2?0x5a:0)};
    return cl_open(&L,p);
}
static uint8_t send(uint16_t id,uint8_t dlc,const uint8_t *d,uint8_t *out){
    uint8_t p[11]={(uint8_t)id,(uint8_t)(id>>8),dlc};memcpy(p+3,d,8);return cl_send(&L,p,out);
}
/* ECU peer: answers 0x7E0 single frames on 0x7E8; long answer for 0x23. */
static unsigned peer_stmin=922;
static void ecu(struct sim *s,const uint8_t *f){
    uint16_t id=(uint16_t)((f[0]<<3)|(f[1]>>5));
    uint8_t r[8]={0};
    if(id==0x7e0&&f[5]==0x02&&f[6]==0x09){r[0]=6;r[1]=0x49;r[2]=f[7];r[3]=1;r[4]=0xaa;schedule(s->now+500,0x7e8,0,8,r);}
    if(id==0x7e0&&f[5]==0x05&&f[6]==0x23){              /* 0x23 read of 128 bytes: FF + 18 CF */
        uint8_t ff[8]={0x10,129,0x63,0,1,2,3,4};schedule(s->now+500,0x7e8,0,8,ff);
    }
    if(id==0x7e0&&(f[5]>>4)==3){                         /* flow control: stream CFs */
        uint32_t t=s->now+200;
        for(uint8_t seq=1,pos=5;pos<128;seq++,pos=(uint8_t)(pos+7)){
            uint8_t cf[8]={(uint8_t)(0x20|(seq&15))};
            for(uint8_t i=0;i<7;i++)cf[1+i]=(uint8_t)(pos+i);
            schedule(t,0x7e8,0,8,cf);t+=peer_stmin;
        }
    }
    if(id==0x6a0){r[0]=0xff;r[1]=0;r[2]=f[6];schedule(s->now+400,0x6a1,0,8,r);}
}
static void noise(uint32_t from,uint32_t to,uint32_t every){
    uint8_t d[8]={0x45,0x22,0x64,0x0b,0x22,0x1e,0,0x75};
    for(uint32_t t=from;t<to;t+=every){schedule(t,0x316,0,8,d);schedule(t+every/2,0x7e9,0,8,d);
        if((t/every)%7==0)schedule(t+every/3,0x7e8,1,8,d);}   /* extended 0x7E8 must not pass */
}
/* Firmware main loop polls the controller between host commands. */
static void fw_idle(uint32_t ticks){uint32_t end=S.now+ticks;while(S.now<end){advance(S.now+40);cl_poll(&L);}}
static int recv_all(struct cl_frame *out,int max,uint32_t poll_gap,uint32_t until){
    int n=0;uint8_t o[32];
    while(S.now<until){
        fw_idle(poll_gap);
        uint8_t len=cl_recv(&L,o);assert(len==6+11*o[1]);
        for(uint8_t k=0;k<o[1];k++){
            assert(n<max);const uint8_t *w=o+6+11*k;
            out[n].id=(uint16_t)(w[0]|(w[1]<<8));out[n].dlc=w[2];memcpy(out[n].data,w+3,8);n++;
        }
    }
    return n;
}

#ifndef SIM_ONLY
int main(void){
    uint8_t out[6],d[8]={0};struct cl_frame got[512];
    srand(7);

    /* 1. The R6 defect: 0xE8 in RXMnSIDL can never verify on real silicon. */
    sim_reset();link_reset();
    { uint8_t tx[3]={2,0x21,0xe8},rx[3],v; spi(0,tx,rx,3); cl_read(&L,0x21,&v); assert(v==0xe0); }
    puts("PASS: model reproduces R6 field failure (RXM0SIDL 0xE8 reads back 0xE0)");

    /* 2. Loopback: 10000 frames through the same open/send/recv path used on the car. */
    sim_reset();link_reset();
    assert(open_link(3,0x7e0,0x7ff)==CL_OK&&L.state==CL_LOOPBACK&&opmode()==0x40);
    assert(S.r[0x21]==0xe0&&S.r[0x01]==0x00&&(S.r[0x60]&0x64)==0x04);
    for(unsigned i=0;i<10000;i++){
        for(int k=0;k<8;k++)d[k]=(uint8_t)rand();
        uint8_t dlc=(uint8_t)(i%9);
        assert(send(0x7e0,dlc,d,out)==CL_OK);
        int n=recv_all(got,4,50,S.now+300);
        assert(n==1&&got[0].id==0x7e0&&got[0].dlc==dlc&&!memcmp(got[0].data,d,dlc));
    }
    assert(cl_close(&L)==CL_OK&&opmode()==0x80&&L.state==CL_CLOSED);
    assert(L.hw_total==0&&L.sw_total==0&&!L.fault);
    puts("PASS: 10000 loopback frames, DLC 0..8, exact data, config mode restored");

    /* 3. Normal mode on a busy bus: only 0x7E8 standard frames pass the hardware filter. */
    sim_reset();link_reset();S.peer=ecu;noise(0,4000000,700);
    assert(open_link(2,0x7e8,0x7ff)==CL_OK&&opmode()==0x00);
    for(unsigned i=0;i<2000;i++){
        uint8_t q[8]={2,9,(uint8_t)(i&0x0f)};
        assert(send(0x7e0,8,q,out)==CL_OK);
        int n=recv_all(got,8,200,S.now+2000);
        assert(n==1&&got[0].id==0x7e8&&got[0].data[1]==0x49&&got[0].data[2]==(i&0x0f));
    }
    assert(L.hw_total==0&&L.sw_total==0);
    puts("PASS: 2000 request/response pairs among ~11000 unrelated and extended frames, filter exact");

    /* 4. ISO-TP style burst: FF, host FC, 18 CFs at 1 ms STmin, host polls every 2.5 ms. */
    for(unsigned i=0;i<200;i++){
        uint8_t q[8]={5,0x23,0x84,0,0};
        assert(send(0x7e0,8,q,out)==CL_OK);
        int n=recv_all(got,64,300,S.now+1500);assert(n==1&&got[0].data[0]==0x10);
        uint8_t fc[8]={0x30,0,1};assert(send(0x7e0,8,fc,out)==CL_OK);
        n=recv_all(got,64,2300,S.now+40000);
        assert(n==18);
        for(int k=0;k<18;k++)assert(got[k].data[0]==(0x20|((k+1)&15))&&got[k].data[1]==(uint8_t)(5+7*k));
    }
    assert(L.hw_total==0&&L.sw_total==0);
    puts("PASS: 200 x 129-byte ISO-TP bursts, order preserved, no drops at 1 ms STmin");

    /* 5. Too-slow host is detected, never silent. */
    { uint8_t q[8]={5,0x23,0x84,0,0},fc[8]={0x30,0,0};uint8_t o[32];
      peer_stmin=150;assert(send(0x7e0,8,q,out)==CL_OK);recv_all(got,64,300,S.now+1500);
      assert(send(0x7e0,8,fc,out)==CL_OK);fw_idle(20000);
      cl_recv(&L,o);assert(o[4]>0||o[3]>0);peer_stmin=922; }
    assert(L.sw_total>0||L.hw_total>0);
    puts("PASS: overrun reported to host (software and/or hardware overflow counters)");
    assert(cl_close(&L)==CL_OK);

    /* 6. No ACK on the bus: bounded wait, abort, TXREQ clear, nothing pending. */
    sim_reset();link_reset();S.ecu_acks=0;
    assert(open_link(2,0x7e8,0x7ff)==CL_OK);
    assert(send(0x7e0,8,d,out)==CL_TIMEOUT&&!(S.r[0x30]&8)&&!(S.r[0x0f]&0x10));
    assert(cl_close(&L)==CL_OK&&opmode()==0x80);
    puts("PASS: unacknowledged frame aborted after bounded wait, controller restored");

    /* 7. Refusals: listen-only cannot send, unlisted IDs, normal without magic. */
    sim_reset();link_reset();
    assert(open_link(1,0,0)==CL_OK&&opmode()==0x60&&(S.r[0x60]&0x60)==0x60);
    assert(send(0x7e0,8,d,out)==CL_REFUSED&&S.tx_count==0);
    assert(cl_close(&L)==CL_OK);
    { uint8_t p[8]={2,0xe8,7,0xff,7,0,0,0};assert(cl_open(&L,p)==CL_REFUSED&&opmode()==0x80); }
    assert(open_link(2,0x7e8,0x7ff)==CL_OK);
    assert(send(0x123,8,d,out)==CL_REFUSED&&send(0x7e8,8,d,out)==CL_REFUSED&&send(0x7e0,9,d,out)==CL_REFUSED);
    assert(S.tx_count==0);
    puts("PASS: listen-only never transmits; TX allow-list, DLC and normal-mode confirmation enforced");

    /* 8. Listen-only receive-all keeps extended frames and sustained traffic without mode toggling. */
    sim_reset();link_reset();noise(0,2000000,1200);
    assert(open_link(1,0,0)==CL_OK);
    { int n=recv_all(got,512,100,S.now+60000);assert(n>50); }
    { unsigned seen=0;uint8_t o[32];
      for(unsigned i=0;i<4000;i++){fw_idle(250);cl_recv(&L,o);seen+=o[1];}
      assert(seen>2000&&L.hw_total==0&&L.sw_total==0&&opmode()==0x60); }
    puts("PASS: sustained listen-only reception, no overflow, single mode entry");

    /* 9. SPI failure latches, later opens refused until controller reset. */
    sim_reset();link_reset();
    assert(open_link(3,0x7e0,0x7ff)==CL_OK);
    S.spi_fail_after=3;assert(send(0x7e0,8,d,out)==CL_SPI&&L.fault);
    S.spi_fail_after=-1;assert(open_link(3,0x7e0,0x7ff)==CL_REFUSED);
    puts("PASS: SPI fault latched and blocks further use");
    puts("ALL CAN LINK TESTS PASSED (model only; not hardware evidence)");
    return 0;
}
#endif
