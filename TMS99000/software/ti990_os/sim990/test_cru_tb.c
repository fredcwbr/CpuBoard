/* Host-only regression harness. Uses real CPU/device code, no socket threads. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "simio.c" /* include real dispatch to observe its static request bits */

extern Device devices[MAXDEVICES];
extern int devcnt, model, run, mapenabled;
extern uint16 wpreg, statreg;
extern uint8 memory[MEMSIZE];
extern void testbit(uint16);
static unsigned checks, failures;
static void check(int ok, const char *what) {
  checks++;
  if (!ok && failures++ < 12) fprintf(stderr,"FAIL: %s\n",what);
}
static void reset_case(void) {
  int i;
  memset(devices,0,sizeof(Device)*MAXDEVICES);
  memset(memory,0,MEMSIZE);
  devcnt=4; model=10; wpreg=0x8000; statreg=0x000f; mapenabled=0;
  for(i=0;i<4;i++) {
    devices[i].type=VDT911;devices[i].fd=DEV_VDT;
    devices[i].devaddr=0x100+i*0x20;devices[i].cdevaddr=0x110+i*0x20;
    devices[i].intlvl=10;devices[i].intenabled=1;
    devices[i].inchar='A'+i;devices[i].info.vdtinfo.kbchar=1;
    devices[i].info.vdtinfo.wrdsel=0;
  }
  for(i=0;i<16;i++) clrinterrupt(i);
}
int main(void) {
  int u,bit,d,sel,j;uint16 r12,effective;unsigned expected;
  /* All 16 aligned R12 aliases, every signed 8-bit displacement, both words.
     Check all device windows, not only exact original aliases. */
  for(u=0;u<4;u++)for(bit=0;bit<16;bit++)for(d=-128;d<=127;d++) {
    r12=(uint16)(0x100+u*32+bit*2);
    effective=(uint16)(r12+d*2);
    if(effective<0x100 || effective>=0x180) continue;
    for(sel=0;sel<2;sel++) {
      reset_case();
      for(j=0;j<4;j++)devices[j].info.vdtinfo.wrdsel=sel;
      putreg(12,r12);testbit((uint16)(0x1f00 | (d&255)));
      expected=(effective-0x100)/32;
      check(getreg(12)==r12,"TB must not rewrite guest R12");
      check(!!(statreg&0x2000)==(((effective-0x100)%32)==30),"correct EQ for keyboard-ready bit");
      for(j=0;j<4;j++)check(devices[j].info.vdtinfo.kbchar==!(j==(int)expected && (effective%32)==30),"only selected ready latch consumed");
      check(!!chkinterrupt(10)==((effective%32)==30 && sel==0),"preserve existing ready/interrupt side effects");
    }
  }
  /* Explicit scanner reproducer, including no-ready and interrupts disabled. */
  for(u=0;u<4;u++)for(sel=0;sel<2;sel++) {
    reset_case();putreg(12,0x11e + u*32);devices[u].info.vdtinfo.wrdsel=sel;
    testbit(0x1f00);check(!!(statreg&0x2000),"scanner TB 0 at terminal bit15");
    reset_case();putreg(12,0x11e + u*32);devices[u].info.vdtinfo.kbchar=0;
    testbit(0x1f00);check(!(statreg&0x2000),"scanner no-ready returns EQ clear");
    reset_case();putreg(12,0x11e + u*32);devices[u].intenabled=0;
    testbit(0x1f00);check(!!(statreg&0x2000)&&!chkinterrupt(10),"ready test with interrupt disabled");
  }
  /* Legacy driver's exact base/control API stays valid. */
  reset_case();putreg(12,0x100);v911tb(&devices[0],15);
  check(!!(statreg&0x2000),"legacy base interface");
  reset_case();putreg(12,0x110);v911tb(&devices[0],7);
  check(!!(statreg&0x2000),"legacy control interface");
  /* Non-VDT printer dispatch is unchanged. */
  reset_case();devcnt=1;devices[0].type=PRINTER;devices[0].devaddr=0x180;
  devices[0].cdevaddr=0;devices[0].intenabled=1;
  putreg(12,0x180);testbit(0x1f0b);check(!!(statreg&0x2000),"printer ready dispatch");
  printf("CRU TB: %u checks, %u failures\n",checks,failures);
  return failures?1:0;
}
