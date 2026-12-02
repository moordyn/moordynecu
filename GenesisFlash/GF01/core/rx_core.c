/* GF01 portable passive receive core; mockable SPI transaction boundary.
 * No controller configuration, transmission or ECU operations. */
#include <stdint.h>
#include <stddef.h>
#define CAP 8u
struct frame { uint32_t id; uint8_t ext,rtr,dlc,len,data[8]; };
/* Exchange must hold CS for all n bytes and deassert it on return.
 * Return 0 on success; otherwise the hardware outcome is uncertain. */
typedef int (*exchange)(void *,const uint8_t *,uint8_t *,size_t);
struct rx_core {
    exchange spi; void *ctx;
    struct frame q[CAP]; uint8_t head,count,fault;
    uint32_t reads,queued,hw_overflow,sw_overflow,io_errors;
};
static int io(struct rx_core *s,const uint8_t *tx,uint8_t *rx,size_t n){
    if(s->spi(s->ctx,tx,rx,n)==0)return 0;
    s->io_errors++; s->fault=1; return -1;
}
static int snapshot(struct rx_core *s,uint8_t *flags){
    uint8_t tx[4]={3,0x2c,0,0},rx[4];
    if(io(s,tx,rx,4))return -1;
    if(rx[3]&0xc0){s->hw_overflow++;s->fault=1;return -1;}
    *flags=rx[2]&3u;return 0;
}
static int take(struct rx_core *s,unsigned b){
    uint8_t tx[14]={0},rx[14];struct frame f={0};
    if(s->count==CAP){s->sw_overflow++;s->fault=1;return -1;}
    tx[0]=(uint8_t)(b?0x94:0x90);
    if(io(s,tx,rx,14))return -1;
    s->reads++;
    const uint8_t *p=rx+1;
    f.ext=(p[1]&8u)!=0; f.id=((uint32_t)p[0]<<3)|(p[1]>>5);
    if(f.ext)f.id=(f.id<<18)|((uint32_t)(p[1]&3u)<<16)|((uint32_t)p[2]<<8)|p[3];
    f.rtr=(f.ext?(p[4]&0x40u):(p[1]&0x10u))!=0;
    f.dlc=p[4]&15u; f.len=f.dlc>8?8:f.dlc;
    if(!f.rtr)for(unsigned i=0;i<f.len;i++)f.data[i]=p[5+i];
    s->q[(s->head+s->count)%CAP]=f;s->count++;s->queued++;return 0;
}
/* Single owner only. Read at most two buffers per invocation. A fresh
 * snapshot after buffer 0 detects arrivals into buffer 1. Never explicitly
 * clear RXnIF after READ RX BUFFER; CS release already does that. */
int rx_poll(struct rx_core *s){
    uint8_t flags;int n=0;
    if(s->fault)return -1;
    if(snapshot(s,&flags))return -1;
    if(flags&1u){if(take(s,0))return -1;n++;if(snapshot(s,&flags))return -1;}
    if(flags&2u){if(take(s,1))return -1;n++;}
    if(snapshot(s,&flags))return -1;
    return n;
}
int rx_pop(struct rx_core *s,struct frame *f){
    if(!s->count)return 0;
    *f=s->q[s->head];s->head=(s->head+1u)%CAP;s->count--;return 1;
}
#ifdef GF01_TEST
#include <string.h>
#include <assert.h>
#include <stdio.h>
struct mock {uint8_t flags,errors,arrive,fail;uint8_t raw[2][13];unsigned reads[2];};
static int mock_spi(void *ctx,const uint8_t *tx,uint8_t *rx,size_t n){
    struct mock *m=ctx;memset(rx,0,n);if(m->fail)return -1;
    if(tx[0]==3){assert(n==4&&tx[1]==0x2c);rx[2]=m->flags;rx[3]=m->errors;return 0;}
    assert(n==14&&(tx[0]==0x90||tx[0]==0x94));unsigned b=tx[0]==0x94;
    assert(m->flags&(1u<<b));memcpy(rx+1,m->raw[b],13);m->reads[b]++;
    m->flags&=(uint8_t)~(1u<<b);if(!b&&m->arrive){m->flags|=2;m->arrive=0;}return 0;
}
int main(void){
    struct mock m={0};struct rx_core s={.spi=mock_spi,.ctx=&m};struct frame f;
    uint8_t sample[13]={0xd4,0x20,0xaa,0xbb,8,0xff,0,0x2a,0,0x48,0x28,0,0x8a};
    memcpy(m.raw[0],sample,13);memcpy(m.raw[1],sample,13);
    for(unsigned i=0;i<100000;i++){
        m.flags=1;m.arrive=1;assert(rx_poll(&s)==2);assert(rx_poll(&s)==0);
        for(unsigned j=0;j<2;j++){assert(rx_pop(&s,&f));assert(f.id==0x6a1&&!f.ext&&!f.rtr&&f.len==8);assert(!memcmp(f.data,sample+5,8));}
        assert(!rx_pop(&s,&f));
    }
    assert(s.reads==200000&&s.queued==200000&&m.reads[0]==100000&&m.reads[1]==100000);
    puts("PASS: 200000 mock buffer reads, arrivals during RX0, identical frames retained");
    m.raw[0][0]=0xff;m.raw[0][1]=0xeb;m.raw[0][2]=0xff;m.raw[0][3]=0xff;m.raw[0][4]=0x4f;
    m.flags=1;assert(rx_poll(&s)==1);assert(rx_pop(&s,&f));assert(f.id==0x1fffffff&&f.ext&&f.rtr&&f.dlc==15&&f.len==8&&f.data[0]==0);
    puts("PASS: extended identifier, remote frame and DLC bounds");
    for(unsigned i=0;i<CAP;i++){m.flags=1;assert(rx_poll(&s)==1);}m.flags=1;
    assert(rx_poll(&s)==-1&&s.sw_overflow==1&&m.flags==1);assert(rx_poll(&s)==-1);
    memset(&s,0,sizeof s);s.spi=mock_spi;s.ctx=&m;m.errors=0x40;
    assert(rx_poll(&s)==-1&&s.hw_overflow==1);m.errors=0;
    memset(&s,0,sizeof s);s.spi=mock_spi;s.ctx=&m;m.fail=1;assert(rx_poll(&s)==-1&&s.io_errors==1);
    puts("PASS: software overflow, hardware overflow, SPI failure latch");
    return 0;
}
#endif
