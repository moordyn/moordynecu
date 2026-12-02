/* Host stubs for running gf01_main.c logic on a PC. Test only. */
#ifndef HOSTSTUB_IO_H
#define HOSTSTUB_IO_H
#include <stdint.h>
extern volatile uint8_t *stub_reg(int r);
extern volatile uint16_t *stub_tcnt1(void);
#define UCSR0A (*stub_reg(0))
#define UCSR0B (*stub_reg(1))
#define UCSR0C (*stub_reg(2))
#define UBRR0H (*stub_reg(3))
#define UBRR0L (*stub_reg(4))
#define UDR0   (*stub_reg(5))
#define TCCR1A (*stub_reg(6))
#define TCCR1B (*stub_reg(7))
#define SPCR   (*stub_reg(8))
#define PORTD  (*stub_reg(9))
#define TCNT1  (*stub_tcnt1())
#define URSEL0 7
#define UCSZ01 2
#define UCSZ00 1
#define RXEN0 4
#define TXEN0 3
#define RXCIE0 7
#define FE0 4
#define DOR0 3
#define UPE0 2
#define UDRE0 5
#define TXC0 6
#define CS11 1
#define WDRF 3
#endif
