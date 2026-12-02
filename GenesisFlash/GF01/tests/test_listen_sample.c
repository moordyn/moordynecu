#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
struct rx_core { uint8_t head,count,fault; };
static uint8_t regs[128];
static unsigned ops,mode_writes,polls,drains;
static int deny_listen,deny_restore,wrong_readback,overflow,poll_fault,arrival,late,spi_fail;
static uint16_t timer;
static uint16_t clock_mock(void){timer+=100;return timer;}
static int io(struct rx_core *r,const uint8_t *tx,uint8_t *rx,size_t n){
    ++ops; memset(rx,0,n);
    if(spi_fail){r->fault=1;return -1;}
    switch(tx[0]){
    case 3: assert(n==3);rx[2]=regs[tx[1]];if(wrong_readback&&tx[1]==0x29)rx[2]^=1;break;
    case 2: assert(n==3);assert((regs[0x0e]&0xe0)==0x80);assert(tx[1]==0x28||tx[1]==0x29||tx[1]==0x2a||tx[1]==0x60||tx[1]==0x70);regs[tx[1]]=tx[2];break;
    case 5: assert(n==4&&tx[1]==0x0f&&tx[2]==0xe0);assert(tx[3]==0x60||tx[3]==0x80);++mode_writes;
        if((tx[3]==0x60&&!deny_listen)||(tx[3]==0x80&&!deny_restore)){
            regs[0x0e]=tx[3];if(tx[3]==0x80&&late)regs[0x2c]=3;
        }break;
    case 0x90:case 0x94:assert(n==14);++drains;regs[0x2c]&=(uint8_t)~(tx[0]==0x90?1:2);break;
    default:assert(!"unexpected SPI instruction");
    }return 0;
}
static int snapshot(struct rx_core *r,uint8_t *flags){if(overflow){r->fault=1;return -1;}*flags=regs[0x2c]&3;return 0;}
static int rx_poll(struct rx_core *r){++polls;assert(regs[0x0e]==0x60);if(poll_fault&&polls==(unsigned)poll_fault){r->fault=1;return -1;}if(arrival&&polls==2){r->count=2;return 2;}return 0;}
#include "listen_sample.h"
static void reset(struct rx_core *r){memset(r,0,sizeof *r);memset(regs,0,sizeof regs);regs[0x0e]=0x80;ops=mode_writes=polls=drains=0;deny_listen=deny_restore=wrong_readback=overflow=poll_fault=arrival=late=spi_fail=0;timer=0;}
int main(void){struct rx_core r;uint8_t restored;unsigned n;
    reset(&r);arrival=1;late=1;assert(listen_sample(&r,clock_mock,&restored)==1&&restored&&r.count==2&&drains==2&&regs[0x0e]==0x80&&!r.fault);
    reset(&r);assert(listen_sample(&r,clock_mock,&restored)==0&&restored&&polls>0&&polls<=128&&!r.fault);
    reset(&r);deny_listen=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault&&!polls);
    reset(&r);deny_restore=1;arrival=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&!restored&&r.fault);n=ops;assert(listen_sample(&r,clock_mock,&restored)==-1&&ops==n);
    reset(&r);wrong_readback=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault&&!polls);
    reset(&r);regs[0x2c]=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault&&!polls);
    reset(&r);overflow=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault&&!polls);
    reset(&r);poll_fault=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault);
    reset(&r);poll_fault=2;assert(listen_sample(&r,clock_mock,&restored)==-1&&restored&&r.fault&&polls==2);
    reset(&r);spi_fail=1;assert(listen_sample(&r,clock_mock,&restored)==-1&&!restored&&r.fault);
    reset(&r);timer=65000;arrival=1;assert(listen_sample(&r,clock_mock,&restored)==1&&restored&&!r.fault);
    reset(&r);assert(sample_mode(&r,0,clock_mock)==-1&&!ops);
    puts("PASS: sample, residual drain, timeout, mode readback faults, stale buffer, overflow, receive/SPI fault, timer rollover, no normal-mode request");return 0;
}
