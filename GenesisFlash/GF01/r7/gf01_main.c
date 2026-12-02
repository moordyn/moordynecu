/* GF01 R7 application: framed UART host protocol + generic CAN link.
 * Kept from R5/R6 (verified on hardware): early watchdog capture, HXCB
 * GPIO/SPI init, 115200 interrupt UART ring, CRC framing, maintenance
 * tickets, watchdog reset and bootloader handoff, application readback.
 * Replaced: passive sampler and CCP transaction engine -> can_link.h.
 * No ECU logic in firmware. Transmit is limited to allow-listed IDs. */
#if !defined(__AVR_ATmega162__) && !defined(GF01_HOST_TEST)
#error ATmega162 required
#endif
#ifdef GF01_HOST_TEST
#define GF_NOINIT
#define GF_NOINIT_USED
extern void stub_boot(void);
#else
#define GF_NOINIT __attribute__((section(".noinit")))
#define GF_NOINIT_USED __attribute__((section(".noinit"),used))
#endif
#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/wdt.h>
#include <avr/pgmspace.h>
#include <util/atomic.h>
#include <stdint.h>
#include <stddef.h>
#include "framing.c"
#include "maintenance.h"
#include "can_link.h"
volatile uint8_t gf_reset_flags GF_NOINIT_USED;
static volatile uint16_t reset_marker GF_NOINIT;
void gf_spi_init(void);
int gf_spi_exchange(void *,const uint8_t *,uint8_t *,size_t);

/* avr-libc .init3: capture MCUCSR, disable watchdog before C runtime. */
#ifndef GF01_HOST_TEST
__asm__(
    ".pushsection .init3, \"ax\", @progbits\n"
    ".global gf_early_watchdog\n"
    "gf_early_watchdog:\n"
    "cli\n"
    "wdr\n"
    "in r25, 0x34\n"
    "out 0x34, r1\n"
    "ldi r24, 0x18\n"
    "out 0x21, r24\n"
    "out 0x21, r1\n"
    "sts gf_reset_flags, r25\n"
    ".popsection\n"
);
#endif

#define GF_VERSION 7u
#define BAUD_DIV 3u /* 115200 at 7.3728 MHz */
#define RX_MASK 63u
#define DEADLINE_TICKS 30000u
static struct gf_parser parser;
static struct can_link link;
static uint16_t uart_last;
static volatile uint32_t uart_errors;
static uint32_t parser_errors;
static volatile uint8_t rx_head,rx_tail,rx_fault;
static volatile uint8_t rx_ring[RX_MASK+1u];
static uint8_t controller_ok,reset_pending,requested_reset,boot_pending;
static struct gf_ticket ticket;
static uint32_t elapsed_ticks,controller_resets;
static uint16_t last_tick;
static void sat(uint32_t *v){if(*v!=UINT32_MAX)++*v;}
static uint16_t tick(void){return TCNT1;}
static void uart_init(void){
    UCSR0B=0;UCSR0A=0;UBRR0H=0;UBRR0L=BAUD_DIV;
    UCSR0C=(1u<<URSEL0)|(1u<<UCSZ01)|(1u<<UCSZ00);
    UCSR0B=(1u<<RXEN0)|(1u<<TXEN0)|(1u<<RXCIE0);
    TCCR1A=0;TCCR1B=(1u<<CS11);TCNT1=0;
}
ISR(USART0_RXC_vect){
    uint8_t status=UCSR0A,value=UDR0;
    uint8_t next=(uint8_t)((rx_head+1u)&RX_MASK);
    if((status&((1u<<FE0)|(1u<<DOR0)|(1u<<UPE0)))||next==rx_tail){
        if(uart_errors!=UINT32_MAX)++uart_errors;
        rx_fault=1;return;
    }
    if(!rx_fault){rx_ring[rx_head]=value;rx_head=next;}
}
static int uart_get(uint8_t *b){
    int result=0;
    ATOMIC_BLOCK(ATOMIC_RESTORESTATE){
        if(rx_fault){rx_tail=rx_head;rx_fault=0;result=-1;}
        else if(rx_tail!=rx_head){
            *b=rx_ring[rx_tail];rx_tail=(uint8_t)((rx_tail+1u)&RX_MASK);result=1;
        }
    }
    return result;
}
static uint32_t uart_error_snapshot(void){
    uint32_t v;ATOMIC_BLOCK(ATOMIC_RESTORESTATE){v=uart_errors;}return v;
}
static uint8_t reply[2u*GF_MAX_BODY+2u],reply_n,reply_at;
static void push(uint8_t b){
    if(b==GF_FLAG||b==GF_ESC){reply[reply_n++]=GF_ESC;b^=0x20u;}
    reply[reply_n++]=b;
}
static void answer(uint8_t kind,const uint8_t *seq,const uint8_t *data,uint8_t n){
    uint8_t body[GF_HEAD+GF_MAX_PAYLOAD];
    if(n>GF_MAX_PAYLOAD||reply_at!=reply_n)return;
    body[0]=1;body[1]=kind;
    for(uint8_t i=0;i<4;i++)body[i+2]=seq[i];
    body[6]=n;
    for(uint8_t i=0;i<n;i++)body[7+i]=data[i];
    uint16_t c=gf_crc(body,GF_HEAD+n);
    reply_at=reply_n=0;reply[reply_n++]=GF_FLAG;
    for(uint8_t i=0;i<GF_HEAD+n;i++)push(body[i]);
    push((uint8_t)(c>>8));push((uint8_t)c);
    reply[reply_n++]=GF_FLAG;
}
static void put32(uint8_t *p,uint32_t v){for(uint8_t i=0;i<4;i++){p[i]=(uint8_t)v;v>>=8;}}
static uint32_t get32(const uint8_t *p){
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static void wait_ticks(uint16_t n){uint16_t s=TCNT1;while((uint16_t)(TCNT1-s)<n){}}
/* Unchanged R5/R6 check, verified on hardware: reset, config mode, CNF1 patterns. */
static int config_check(void){
    uint8_t tx[1]={0xc0},rx[1];
    if(gf_spi_exchange(0,tx,rx,1))return -1;
    wait_ticks(2000u);
    uint8_t cmd[3]={2,0x0f,0x80},resp[3];
    if(gf_spi_exchange(0,cmd,resp,3))return -1;
    wait_ticks(5000u);
    cmd[0]=3;cmd[1]=0x0e;cmd[2]=0;
    if(gf_spi_exchange(0,cmd,resp,3)||(resp[2]&0xe0u)!=0x80u)return -1;
    cmd[1]=0x0f;
    if(gf_spi_exchange(0,cmd,resp,3)||(resp[2]&0xe0u)!=0x80u)return -1;
    cmd[1]=0x2a;
    if(gf_spi_exchange(0,cmd,resp,3))return -1;
    uint8_t original=resp[2],ok=1;
    for(uint8_t i=0;i<2;i++){
        uint8_t pattern=i?0x2a:0x15;
        cmd[0]=2;cmd[2]=pattern;
        if(gf_spi_exchange(0,cmd,resp,3)){ok=0;break;}
        cmd[0]=3;cmd[2]=0;
        if(gf_spi_exchange(0,cmd,resp,3)||resp[2]!=pattern){ok=0;break;}
    }
    cmd[0]=2;cmd[2]=original;
    if(gf_spi_exchange(0,cmd,resp,3))return -1;
    cmd[0]=3;cmd[2]=0;
    if(gf_spi_exchange(0,cmd,resp,3)||resp[2]!=original)return -1;
    return ok?0:-1;
}
static void update_time(void){
    uint16_t now=TCNT1;
    elapsed_ticks+=(uint16_t)(now-last_tick);last_tick=now;
    gf_ticket_expire(&ticket,elapsed_ticks);
}
static void controller_reset(const uint8_t *seq){
    uint8_t data[13]={0};
    put32(data+1,link.hw_total);put32(data+5,link.sw_total);put32(data+9,link.io_errors);
    link.state=CL_CLOSED;link.head=link.count=0;
    gf_spi_init();
    controller_ok=(config_check()==0);
    link.fault=!controller_ok;
    if(controller_ok){link.hw_total=link.sw_total=link.io_errors=0;sat(&controller_resets);}
    data[0]=controller_ok;
    answer(0x87,seq,data,13);
}
static const uint8_t reg_addresses[15] PROGMEM={0x0e,0x0f,0x1c,0x1d,0x28,0x29,0x2a,0x2b,0x2c,0x2d,0x30,0x40,0x50,0x60,0x70};
/* Expected payload length per command 1..18; 0xff = unsupported. */
static const uint8_t payload_len[18] PROGMEM={0,0,0xff,0,0,4,4,4,0,2,0,4,0xff,0xff,8,0,11,0};
static void dispatch(void){
    const uint8_t *p=parser.body;
    uint8_t kind=p[1],data[32]={0};
    if(reply_at!=reply_n){sat(&parser_errors);gf_ticket_clear(&ticket);return;}
    update_time();
    if(kind!=7&&kind!=8&&kind!=12)gf_ticket_clear(&ticket);
    if(kind<1||kind>18||pgm_read_byte(&payload_len[kind-1])!=p[6]){
        gf_ticket_clear(&ticket);data[0]=(kind<1||kind>18||pgm_read_byte(&payload_len[kind-1])==0xff)?2:1;
        answer(0xff,p+2,data,1);return;
    }
    if(kind==6){
        if(gf_ticket_issue(&ticket,get32(p+7),get32(p+2),elapsed_ticks)){data[0]=3;answer(0xff,p+2,data,1);return;}
        answer(0x86,p+2,p+7,4);return;
    }
    if(kind==7||kind==8||kind==12){
        if(gf_ticket_take(&ticket,get32(p+7),get32(p+2),elapsed_ticks)){data[0]=3;answer(0xff,p+2,data,1);return;}
        if(kind==7){controller_reset(p+2);return;}
        if(kind==12){
            uint8_t mode=0;
            if(link.state==CL_CLOSED&&!link.fault&&controller_ok&&cl_read(&link,0x0e,&mode)==0&&(mode&0xe0u)==0x80u){
                data[0]=1;UCSR0A=(1u<<TXC0);boot_pending=1;
            }
            answer(0x8c,p+2,data,1);return;
        }
        if(link.state!=CL_CLOSED)cl_close(&link);
        data[0]=1;UCSR0A=(1u<<TXC0);
        answer(0x88,p+2,data,1);reset_pending=1;return;
    }
    uint8_t n=0;
    switch(kind){
    case 1: data[0]='G';data[1]='F';data[2]='0';data[3]='1';data[4]=GF_VERSION;n=5;break;
    case 2: data[0]=controller_ok;data[1]=link.fault;
            put32(data+2,uart_error_snapshot());put32(data+6,parser_errors);n=10;break;
    case 4: /* version, max payload, command bitmap (1..18 minus 3,13,14), baud */
            data[0]=GF_VERSION;data[1]=32;data[2]=0xfb;data[3]=0xcf;data[4]=0x03;data[5]=0;
            put32(data+6,115200UL);n=10;break;
    case 5: data[0]=gf_reset_flags;data[1]=requested_reset;data[2]=controller_ok;data[3]=link.fault;
            put32(data+4,elapsed_ticks);put32(data+8,controller_resets);
            put32(data+12,uart_error_snapshot());put32(data+16,parser_errors);
            put32(data+20,link.hw_total);put32(data+24,link.sw_total);put32(data+28,link.io_errors);n=32;break;
    case 9: for(uint8_t i=0;i<15;i++){
                if(cl_read(&link,pgm_read_byte(&reg_addresses[i]),&data[i+1])){
                    for(uint8_t j=1;j<16;j++){data[j]=0;}
                    break;
                }
                if(i==14)data[0]=1;
            }
            n=16;break;
    case 10:{
            uint16_t at=(uint16_t)p[7]|((uint16_t)p[8]<<8);
            if(at>=0x3c00u||at%30u){data[0]=4;answer(0xff,p+2,data,1);return;}
            data[0]=p[7];data[1]=p[8];
            uint8_t m=(0x3c00u-at<30u)?(uint8_t)(0x3c00u-at):30u;
            for(uint8_t i=0;i<m;i++)data[2+i]=pgm_read_byte_near(at+i);
            n=(uint8_t)(m+2);break;}
    case 11: put32(data,elapsed_ticks);put32(data+4,parser_errors);n=8;break;
    case 15: data[0]=controller_ok?cl_open(&link,p+7):CL_REFUSED;data[1]=link.state;n=2;break;
    case 16: data[0]=cl_close(&link);data[1]=link.state;n=2;break;
    case 17: data[0]=cl_send(&link,p+7,data);n=6;break;
    case 18: n=cl_recv(&link,data);break;
    }
    answer((uint8_t)(0x80u|kind),p+2,data,n);
}
int main(void){
    cli();
    requested_reset=(gf_reset_flags&(1u<<WDRF))&&reset_marker==0x47a5u;
    reset_marker=0;
    uart_init();gf_reset(&parser);
    last_tick=TCNT1;
    wdt_enable(WDTO_1S);
    link.spi=gf_spi_exchange;link.clock=tick;
    gf_spi_init();
    controller_ok=(config_check()==0);
    link.fault=!controller_ok;
    sei();
    for(;;){
        update_time();
        if(reset_pending||boot_pending){
            if(reply_at!=reply_n&&(UCSR0A&(1u<<UDRE0)))UDR0=reply[reply_at++];
            if(reply_at==reply_n&&(UCSR0A&(1u<<TXC0))){
                if(boot_pending){
                    cli();wdt_disable();
                    SPCR=0;PORTD|=(1u<<5);TCCR1B=0;
#ifdef GF01_HOST_TEST
                    stub_boot();
#else
                    __asm__ __volatile__("jmp 0x3c00" ::: "memory");
                    __builtin_unreachable();
#endif
                }
                reset_marker=0x47a5u;wdt_enable(WDTO_15MS);for(;;){}
            }
            continue;
        }
        wdt_reset();
        if(link.state!=CL_CLOSED)cl_poll(&link);
        uint8_t b;int r=uart_get(&b);uint16_t now=TCNT1;
        if(r<0){gf_reset(&parser);gf_ticket_clear(&ticket);}
        if(parser.active&&(parser.used||parser.escape||parser.bad)&&
           (uint16_t)(now-uart_last)>=DEADLINE_TICKS){gf_reset(&parser);gf_ticket_clear(&ticket);sat(&parser_errors);}
        if(r>0){
            uart_last=now;enum gf_event e=gf_feed(&parser,b);
            if(e==GF_FRAME)dispatch();else if(e==GF_BAD){sat(&parser_errors);gf_ticket_clear(&ticket);}
        }
        if(reply_at!=reply_n&&(UCSR0A&(1u<<UDRE0)))UDR0=reply[reply_at++];
    }
}
