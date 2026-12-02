/* GF01 HW46 SPI binding: compile-only candidate. No CAN TX or mode setup. */
#include <stdint.h>
#include <stddef.h>
#ifdef GF01_TEST
static volatile uint8_t regs[64];
#define IO(a) regs[(a)]
#else
#ifndef __AVR_ATmega162__
#error ATmega162 target required
#endif
#define IO(a) (*(volatile uint8_t *)(uintptr_t)((a)+0x20u))
#endif
#define SPCR IO(0x0d)
#define SPSR IO(0x0e)
#define SPDR IO(0x0f)
#define DDRD IO(0x11)
#define PORTD IO(0x12)
#define DDRB IO(0x17)
#define PORTB IO(0x18)
#define CS 0x20u
#define SPI_PINS 0xf0u
#define OUTPUTS 0xb0u
#define POLL_LIMIT 1024u

/* Single owner; caller must prevent concurrent SPI/port manipulation.
 * Pin assignment comes from prior HW46 source, not a new continuity test. */
void gf_spi_init(void) {
    SPCR=0;
    /* Match the verified HXCB board-level idle outputs. */
    PORTD |= CS|0x10u; DDRD |= CS|0x10u;
    PORTB &= (uint8_t)~0x08u; DDRB |= 0x08u;
    DDRB=(uint8_t)((DDRB & ~0x40u)|OUTPUTS);
    SPSR=1; SPCR=0x50u; /* HXCB: mode 0, master, f_cpu/2. */
    (void)SPSR; (void)SPDR;
}
/* Only local SPI transactions. This module contains no CAN commands.
 * Return failure on any timeout or collision, with CS released. */
int gf_spi_exchange(void *ctx,const uint8_t *tx,uint8_t *rx,size_t n) {
    (void)ctx;
    if(!tx || !rx || !n || n>32u || SPCR!=0x50u) return -1;
    PORTD &= (uint8_t)~CS;
    for(size_t i=0;i<n;i++) {
        SPDR=tx[i];
        uint16_t budget=POLL_LIMIT;
        uint8_t status;
        do { status=SPSR; if(status&0xc0u)break; } while(--budget);
        if(!budget || (status&0x40u)) {
            PORTD |= CS;
            SPCR=0; /* Caller must latch fault; no automatic retry. */
            return -1;
        }
        rx[i]=SPDR;
    }
    PORTD |= CS;
    return 0;
}
#ifdef GF01_TEST
#include <assert.h>
#include <stdio.h>
int main(void) {
    uint8_t tx[2]={0x12,0x34},rx[2]={0};
    DDRD=0x93;PORTD=0x41;DDRB=0x0a;PORTB=0x05;
    gf_spi_init();
    assert(DDRD==0xb3 && PORTD==0x71 && DDRB==0xba && PORTB==0x05);
    assert(SPCR==0x50 && SPSR==1);
    SPSR=0x80;assert(gf_spi_exchange(0,tx,rx,2)==0);
    assert(rx[0]==0x12 && rx[1]==0x34 && (PORTD&CS));
    assert(gf_spi_exchange(0,tx,rx,0)==-1 && (PORTD&CS));
    SPSR=0;assert(gf_spi_exchange(0,tx,rx,2)==-1 && (PORTD&CS) && !SPCR);
    assert(gf_spi_exchange(0,tx,rx,2)==-1);
    gf_spi_init();SPSR=0xc0;
    assert(gf_spi_exchange(0,tx,rx,2)==-1 && (PORTD&CS) && !SPCR);
    puts("PASS: register masks, mock exchange, bounds, timeout, collision, CS release");
    return 0;
}
#endif
