#include <stdint.h>
extern uint8_t stub_flash[0x3c00];
#define PROGMEM
#define pgm_read_byte(p) (*(const uint8_t*)(p))
#define pgm_read_byte_near(a) (stub_flash[(a)])

