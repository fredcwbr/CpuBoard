/* Exercise real reference attach, TILINE dispatch and disk I/O.
 * Academia Co-scientist / GPT-6.1 Sol. Synthetic sparse DS300s only.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "simio.c"
extern uint8 memory[MEMSIZE];
extern int devcnt,model,mapenabled;
extern uint32 memlen;
extern uint16 statreg;
static unsigned checks;
#define REQUIRE(x) do { checks++; if(!(x)) { fprintf(stderr,"FAIL line %d: %s (%s)\n",__LINE__,#x,view[0]); exit(1); } } while(0)
#define NSECT (803u*19u*61u)
static void be32(FILE *f,uint32 n) { int i; for(i=3;i>=0;i--) fputc((n>>(i*8))&255,f); }
static unsigned char pattern(unsigned u,unsigned lba,unsigned i) { return (unsigned char)(u*29+lba*7+i); }
static void make_disk(unsigned u) {
    char name[32]; FILE *f; unsigned n,i;
    static const unsigned sectors[]={0,1,2,3,60,61,1158,1159,NSECT-1};
    sprintf(name,"disk%u.dsk",u); f=fopen(name,"w+b"); REQUIRE(f!=NULL);
    be32(f,803);be32(f,19);be32(f,61);be32(f,256);
    REQUIRE(!fseek(f,16L+(long)NSECT*256-1,SEEK_SET));fputc(0,f);
    for(n=0;n<sizeof(sectors)/sizeof(sectors[0]);n++) {
        REQUIRE(!fseek(f,16L+(long)sectors[n]*256,SEEK_SET));
        for(i=0;i<256;i++) fputc(pattern(u,sectors[n],i),f);
    }
    REQUIRE(!fclose(f));
}
static uint16 command(unsigned c,unsigned u,unsigned cmd,unsigned cy,unsigned h,unsigned s,unsigned len,uint32 dma,int irq) {
    uint32 base=0x1ff800+c*32;
    puttiline(base+2,(cmd<<8)|h,0);puttiline(base+4,s,0);puttiline(base+6,cy,0);
    puttiline(base+8,len,0);puttiline(base+10,dma&65535,0);
    puttiline(base+12,((8u>>u)<<8)|(dma>>16),0);puttiline(base+14,irq?0x1000:0,0);
    return gettiline(base+14,0);
}
int main(void) {
    unsigned g,c,u,i,k; char text[80];
    model=10;memlen=512*1024;mapenabled=0;statreg=15;devcnt=0;
    memset(memory,0,sizeof(memory));memset(devices,0,sizeof(devices));
    for(g=0;g<8;g++) {
        make_disk(g);
        sprintf(text,"d%u >%04X %u disk%u.dsk",g,g<4?0xf800:0xf820,g<4?13:12,g);
        attachdev(text); REQUIRE(devcnt==(int)g+1); REQUIRE(devices[g].unit==(8>>(g%4)));
        REQUIRE(devices[g].info.dskinfo.cyls==803);
    }
    strcpy(text,"d8 >F840 12 disk0.dsk");attachdev(text); REQUIRE(devcnt==8);
    strcpy(text,"d4 >F800 13 disk4.dsk");attachdev(text);REQUIRE(devcnt==8);REQUIRE(devices[4].devaddr==0xf820);
    strcpy(text,"d7 >F820 11 disk7.dsk");attachdev(text);REQUIRE(devices[7].intlvl==12);
    printf("ATTACH D0..D7: two four-unit banks; collision and IRQ mismatch rejected OK\n");
    for(c=0;c<2;c++) for(u=0;u<4;u++) {
        uint32 base=0x1ff800+c*32;
        REQUIRE(!(command(c,u,0,0,0,0,6,0x10000,0)&0x2000));
        REQUIRE(GETMEM0(0x10000)==0x1e80);REQUIRE(GETMEM0(0x10002)==0x3d00);REQUIRE(GETMEM0(0x10004)==0x9b23);
        for(k=0;k<4;k++) {
            unsigned cy=k==1?802:0,h=k==1?18:(k==3?18:0),s=k==1?60:(k>=2?60:0);
            unsigned len=k==2?288:(k==3?512:256),lba=(cy*19+h)*61+s;
            memset(memory+0x10000,0xa5,len+2);
            REQUIRE(!(command(c,u,2,cy,h,s,len,0x10000,1)&0x2000));
            for(i=0;i<len;i++) REQUIRE(memory[0x10000+i]==pattern(c*4+u,lba+i/256,i%256));
            REQUIRE(memory[0x10000+len]==0xa5);REQUIRE(chkinterrupt(c?12:13));
            printf("REFERENCE READ C%u U%u CHS=%u/%u/%u bytes=%u W7=%04X IRQ=%u OK\n",c,u,cy,h,s,len,GETMEM0(base+14),c?12:13);
        }
        for(i=0;i<288;i++) memory[0x11000+i]=(uint8)(g+i+c*4+u);
        REQUIRE(!(command(c,u,3,0,0,2,288,0x11000,0)&0x2000));
        REQUIRE(!(command(c,u,2,0,0,2,512,0x12000,0)&0x2000));
        REQUIRE(!memcmp(memory+0x11000,memory+0x12000,288));
        for(i=288;i<512;i++) REQUIRE(memory[0x12000+i]==0);
        REQUIRE(command(c,u,2,803,0,0,256,0x10000,0)&0x2000);
        REQUIRE(command(c,u,2,0,19,0,256,0x10000,0)&0x2000);
        REQUIRE(command(c,u,2,0,0,61,256,0x10000,0)&0x2000);
        printf("REFERENCE WRITE C%u U%u readback/short-write-zero-fill and invalid CHS OK\n",c,u);
    }
    REQUIRE(chkinterrupt(12)&&chkinterrupt(13));clrinterrupt(12);REQUIRE(chkinterrupt(13));
    for(g=0;g<8;g++) REQUIRE(!fclose(devices[g].fd));
    printf("PASS reference dual TILINE: %u checks; real attachment, DMA, eight sparse synthetic DS300 files\n",checks);
    return 0;
}
