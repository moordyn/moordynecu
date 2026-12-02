/* GF01 fixed-rate UART and passive application integration.
 * Engineering link candidate, not a deployment image.
 * No CAN transmission commands, no ECU operations. */
#ifndef __AVR_ATmega162__
#error ATmega162 required
#endif
#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/wdt.h>
#include <avr/pgmspace.h>
#include <stdint.h>
#include <stddef.h>
#include "framing.c"
#include "rx_core.c"
#include "listen_sample.h"
#include "maintenance.h"
volatile uint8_t gf_reset_flags __attribute__((section(".noinit"),used));
static volatile uint16_t reset_marker __attribute__((section(".noinit")));
void gf_spi_init(void);
int gf_spi_exchange(void *,const uint8_t *,uint8_t *,size_t);

/* avr-libc .init3 runs after zero register/stack initialization and
 * before data copy/BSS clear. Fall through to the next startup section.
 * HW46 prior source and iom162.h agree on MCUCSR=0x34, WDTCR=0x21.
 * No calls, return, stack, or uninitialized data access here. */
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

#define BAUD_DIV 0u /* 460800 at inferred 7.3728 MHz, normal speed */
#define DEADLINE_TICKS 30000u
static struct gf_parser parser;
static struct rx_core receiver;
static uint16_t uart_last;
static uint32_t uart_errors, parser_errors;
static uint8_t passive_ok, reset_pending, requested_reset;
static uint8_t boot_pending;
static struct gf_ticket ticket;
static uint32_t elapsed_ticks, controller_resets;
static uint16_t last_tick;
static void sat(uint32_t *v){if(*v!=UINT32_MAX)++*v;}
static void uart_init(void){
    UCSR0B=0; UCSR0A=0; UBRR0H=0; UBRR0L=BAUD_DIV;
    UCSR0C=(1u<<URSEL0)|(1u<<UCSZ01)|(1u<<UCSZ00);
    UCSR0B=(1u<<RXEN0)|(1u<<TXEN0);
    TCCR1A=0; TCCR1B=(1u<<CS11); TCNT1=0;
}
static int uart_get(uint8_t *b){
    uint8_t s=UCSR0A;
    if(!(s&(1u<<RXC0)))return 0;
    *b=UDR0;
    if(s&((1u<<FE0)|(1u<<DOR0)|(1u<<UPE0))){sat(&uart_errors);return -1;}
    return 1;
}
/* No blocking transmit loop. A single bounded reply buffer is drained by
 * the main loop, without a blocking serial transmit wait. */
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
static void put32(uint8_t *p,uint32_t v){
    for(uint8_t i=0;i<4;i++){p[i]=(uint8_t)v;v>>=8;}
}
/* Only fixed local controller register operations. No arbitrary host SPI.
 * Reset leaves MCP2515 in configuration mode. This candidate intentionally
 * starts there and permits only a bounded listen-only sample. */
static int config_check(void){
    uint8_t tx[1]={0xc0},rx[1];
    if(gf_spi_exchange(0,tx,rx,1))return -1;
    uint16_t start=TCNT1;
    while((uint16_t)(TCNT1-start)<2000u){}
    uint8_t cmd[3]={3,0x0e,0},resp[3];
    if(gf_spi_exchange(0,cmd,resp,3))return -1;
    return ((resp[2]&0xe0u)==0x80u)?0:-1;
}
static uint16_t tick(void){return TCNT1;}
static uint32_t get32(const uint8_t *p){
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static void update_time(void){
    uint16_t now=TCNT1;
    elapsed_ticks+=(uint16_t)(now-last_tick);
    last_tick=now;
    gf_ticket_expire(&ticket,elapsed_ticks);
}
/* Explicit local controller recovery, never a vehicle ECU reset. */
static void controller_reset(const uint8_t *seq){
    uint8_t data[13]={0};
    put32(data+1,receiver.hw_overflow);
    put32(data+5,receiver.sw_overflow);
    put32(data+9,receiver.io_errors);
    gf_spi_init();
    passive_ok=(config_check()==0);
    receiver.fault=!passive_ok;
    receiver.head=receiver.count=0;
    if(passive_ok){
        receiver.hw_overflow=receiver.sw_overflow=receiver.io_errors=0;
        sat(&controller_resets);
    }
    data[0]=passive_ok;
    answer(0x87,seq,data,13);
}
static void dispatch(void){
    const uint8_t *p=parser.body;
    if(reply_at!=reply_n){sat(&parser_errors);gf_ticket_clear(&ticket);return;}
    update_time();
    uint8_t kind=p[1];
    if(kind!=7&&kind!=8&&kind!=12)gf_ticket_clear(&ticket);
    if(p[6]!=((kind>=6&&kind<=8)||kind==12?4u:kind==10?2u:0u)){
        gf_ticket_clear(&ticket);uint8_t e=1;answer(0xff,p+2,&e,1);return;
    }
    if(kind==6){
        if(gf_ticket_issue(&ticket,get32(p+7),get32(p+2),elapsed_ticks)){
            uint8_t e=3;answer(0xff,p+2,&e,1);return;
        }
        answer(0x86,p+2,p+7,4);return;
    }
    if(kind==7||kind==8||kind==12){
        if(gf_ticket_take(&ticket,get32(p+7),get32(p+2),elapsed_ticks)){
            uint8_t e=3;answer(0xff,p+2,&e,1);return;
        }
        if(kind==7){controller_reset(p+2);return;}
        if(kind==12){
            /* Do not hand off while controller mode is unknown. */
            uint8_t mode=0,ok=0;
            if(!receiver.fault&&passive_ok&&sample_read(&receiver,0x0e,&mode)==0&&(mode&0xe0u)==0x80u){
                ok=1;UCSR0A=(1u<<TXC0);boot_pending=1;
            }
            answer(0x8c,p+2,&ok,1);return;
        }
        uint8_t ok=1;
        UCSR0A=(1u<<TXC0); /* clear stale TX-complete flag */
        answer(0x88,p+2,&ok,1);reset_pending=1;return;
    }
    if(p[1]==1){
        const uint8_t ident[5]={'G','F','0','1',4};
        answer(0x81,p+2,ident,5);
    }else if(p[1]==2){
        uint8_t data[10]={passive_ok,receiver.fault};
        put32(data+2,uart_errors);put32(data+6,parser_errors);
        answer(0x82,p+2,data,10);
    }else if(p[1]==3){
        uint8_t data[30]={0},restored=0;
        int result=listen_sample(&receiver,tick,&restored);
        data[0]=(result<0)?2:(uint8_t)result;
        data[1]=restored;
        passive_ok=restored;
        if(result==1){
            struct frame f;
            data[2]=receiver.count;
            if(rx_pop(&receiver,&f)){
                data[3]=(uint8_t)(f.ext|(f.rtr<<1));
                put32(data+4,f.id);data[8]=f.dlc;data[9]=f.rtr?0:f.len;
                for(uint8_t i=0;i<data[9];i++)data[10+i]=f.data[i];
            }else{data[0]=2;data[2]=0;receiver.fault=1;}
        }
        receiver.head=receiver.count=0;
        put32(data+18,receiver.hw_overflow);
        put32(data+22,receiver.sw_overflow);
        put32(data+26,receiver.io_errors);
        answer(0x83,p+2,data,30);
    }else if(kind==4){
        /* Capability bits 0..6: identity/status, sample, diagnostics,
         * ticket, controller reset, adapter reset, watchdog. */
        uint8_t data[8]={4,32,0xff,0x03};
        put32(data+4,460800UL);
        answer(0x84,p+2,data,8);
    }else if(kind==5){
        uint8_t data[32]={gf_reset_flags,requested_reset,passive_ok,receiver.fault};
        put32(data+4,elapsed_ticks);put32(data+8,controller_resets);
        put32(data+12,uart_errors);put32(data+16,parser_errors);
        put32(data+20,receiver.hw_overflow);put32(data+24,receiver.sw_overflow);
        put32(data+28,receiver.io_errors);
        answer(0x85,p+2,data,32);
    }else if(kind==9){
        /* Read-only fixed register snapshot; no arbitrary SPI commands. */
        static const uint8_t addresses[]={0x0e,0x0f,0x1c,0x1d,0x28,0x29,0x2a,0x2b,0x2c,0x2d,0x30,0x40,0x50,0x60,0x70};
        uint8_t data[16]={0};
        for(uint8_t i=0;i<sizeof addresses;i++){
            if(sample_read(&receiver,addresses[i],&data[i+1])){
                for(uint8_t j=1;j<sizeof data;j++)data[j]=0;
                receiver.fault=1;break;
            }
            if(i==sizeof addresses-1)data[0]=1;
        }
        answer(0x89,p+2,data,sizeof data);
    }else if(kind==10){
        /* Read back only our application allocation, never boot/EEPROM. */
        uint16_t at=(uint16_t)p[7]|((uint16_t)p[8]<<8);
        if(at>=0x3c00u||at%30u){uint8_t e=4;answer(0xff,p+2,&e,1);return;}
        uint8_t data[32]={p[7],p[8]};
        uint8_t n=(0x3c00u-at<30u)?(uint8_t)(0x3c00u-at):30u;
        for(uint8_t i=0;i<n;i++)data[2+i]=pgm_read_byte_near(at+i);
        answer(0x8a,p+2,data,(uint8_t)(n+2));
    }else if(kind==11){
        /* Local UART/protocol timing echo, no controller IO. */
        uint8_t data[8];put32(data,elapsed_ticks);put32(data+4,parser_errors);
        answer(0x8b,p+2,data,8);
    }else{
        uint8_t e=2;answer(0xff,p+2,&e,1);
    }
}
int main(void){
    cli(); /* Watchdog already handled by .init3. */
    requested_reset=(gf_reset_flags&(1u<<WDRF))&&reset_marker==0x47a5u;
    reset_marker=0;
    uart_init();gf_reset(&parser);
    last_tick=TCNT1;
    wdt_enable(WDTO_1S);
    receiver.spi=gf_spi_exchange;
    gf_spi_init();
    passive_ok=(config_check()==0);
    if(!passive_ok)receiver.fault=1;
    /* Only explicit bounded silent samples; no normal mode or TX. */
    for(;;){
        update_time();
        if(reset_pending||boot_pending){
            if(reply_at!=reply_n&&(UCSR0A&(1u<<UDRE0)))UDR0=reply[reply_at++];
            if(reply_at==reply_n&&(UCSR0A&(1u<<TXC0))){
                if(boot_pending){
                    /* Reference entry used by legacy HXC. UART TX drained,
                     * watchdog off, SPI disabled, timer stopped. Bootloader
                     * initializes its own UART and stack. Compile-only gate. */
                    cli();wdt_disable();
                    SPCR=0;PORTD|=(1u<<5);TCCR1B=0;
                    __asm__ __volatile__("jmp 0x3c00" ::: "memory");
                    __builtin_unreachable();
                }
                reset_marker=0x47a5u;wdt_enable(WDTO_15MS);for(;;){}
            }
            /* If serial never completes, stop petting watchdog. */
            continue;
        }
        wdt_reset();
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
