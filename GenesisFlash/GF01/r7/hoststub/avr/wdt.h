extern void stub_wdt_reset(void);
extern void stub_wdt_enable(int);
#define wdt_reset() stub_wdt_reset()
#define wdt_enable(x) stub_wdt_enable(x)
#define wdt_disable() ((void)0)
#define WDTO_15MS 0
#define WDTO_1S 6

