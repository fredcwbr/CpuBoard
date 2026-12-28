/* Synthetic-only tests of production MMU/controller/exFAT paths.
 * Academia Co-scientist, GPT-6.1 Sol. No TI disk bytes are embedded.
 */
#include "ti990_ds10.h"
#include "ti990_exfat.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SECTORS (803u * 19u * 61u)
#define IMAGE_BYTES (16u + SECTORS * 256u)
#define FILE_CLUSTERS ((IMAGE_BYTES + 1023u) / 1024u)
static uint8_t ram[512u * 1024u], rom[1024];
static tms99000_cpu_t cpu;
static ti990_mmu_t mmu;
static ti990_ds10_t controllers[2];
static ti990_exfat_t fs;
static ti990_exfat_bank_t banks[2];
static unsigned checks, reads, writes;
static int malformed_unit = -1;
static uint32_t fail_block = UINT32_MAX;
struct page { bool used; uint32_t lba; uint8_t data[512]; };
static struct page pages[128];
#define REQUIRE(x) do { checks++; if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
static void le32(uint8_t *p, uint32_t n) { for(unsigned i=0;i<4;i++) p[i]=(uint8_t)(n>>(8*i)); }
static void be32(uint8_t *p, uint32_t n) { for(unsigned i=0;i<4;i++) p[i]=(uint8_t)(n>>(24-8*i)); }
static uint8_t pattern(unsigned u, uint32_t byte) { return (uint8_t)(u*29u + (byte/256u)*7u + byte%256u); }
static uint32_t first_lba(unsigned u) { return 10u + u*FILE_CLUSTERS*2u; }
static void root(uint8_t out[1024]) {
    memset(out,0,1024);
    for(unsigned u=0;u<8;u++) {
        uint8_t *p=out+u*96;
        char name[16]; snprintf(name,sizeof(name),"DS10_%u.DSK",u);
        p[0]=0x85; p[32]=0xc0; p[33]=2; p[35]=10;
        le32(p+52,3u+u*FILE_CLUSTERS); le32(p+56,IMAGE_BYTES);
        p[64]=0xc1;
        for(unsigned i=0;i<10;i++) p[66+i*2]=(uint8_t)name[i];
    }
}
static bool block_read(void *ctx, uint32_t lba, uint8_t out[512]) {
    (void)ctx; reads++;
    if(lba==fail_block) return false;
    for(unsigned i=0;i<128;i++) if(pages[i].used && pages[i].lba==lba) { memcpy(out,pages[i].data,512); return true; }
    memset(out,0,512);
    if(lba==0) {
        memcpy(out+3,"EXFAT   ",8); le32(out+80,2); le32(out+88,8);
        le32(out+92,8*FILE_CLUSTERS+4); le32(out+96,2);
        out[108]=9; out[109]=1; return true;
    }
    if(lba==2) { for(unsigned cl=3;cl<127;cl++) le32(out+cl*4,cl+1); return true; }
    if(lba==8 || lba==9) { uint8_t directory[1024]; root(directory); memcpy(out,directory+(lba-8)*512,512); return true; }
    for(unsigned u=0;u<8;u++) if(lba>=first_lba(u) && lba<first_lba(u)+FILE_CLUSTERS*2u) {
        uint32_t offset=(lba-first_lba(u))*512u;
        for(unsigned i=0;i<512;i++) if(offset+i>=16) out[i]=pattern(u,offset+i-16);
        if(!offset) {
            be32(out,803); be32(out+4,19); be32(out+8,61); be32(out+12,256);
            if((int)u==malformed_unit) be32(out+12,288);
        }
        return true;
    }
    return false;
}
static bool block_write(void *ctx, uint32_t lba, const uint8_t in[512]) {
    (void)ctx; writes++;
    for(unsigned i=0;i<128;i++) if(pages[i].used && pages[i].lba==lba) { memcpy(pages[i].data,in,512); return true; }
    for(unsigned i=0;i<128;i++) if(!pages[i].used) { pages[i].used=true; pages[i].lba=lba; memcpy(pages[i].data,in,512); return true; }
    return false;
}
static void word(uint16_t address, uint16_t value) { tms99000_write_word(&cpu,address,value); }
static uint16_t command(unsigned c, unsigned u, unsigned cmd, unsigned cy, unsigned h, unsigned s, unsigned len, uint32_t dma, bool irq) {
    uint16_t base=(uint16_t)(0xf800+c*32);
    word(base+2,(uint16_t)((cmd<<8)|h)); word(base+4,(uint16_t)s); word(base+6,(uint16_t)cy);
    word(base+8,(uint16_t)len); word(base+10,(uint16_t)dma);
    word(base+12,(uint16_t)(((8u>>u)<<8)|(dma>>16)));
    word(base+14,irq?0x1000:0);
    return tms99000_read_word(&cpu,base+14);
}
static void expect_read(unsigned c,unsigned u,unsigned cy,unsigned h,unsigned s,unsigned len) {
    uint32_t lba=(cy*19u+h)*61u+s, dma=0x10000;
    memset(ram+dma-2,0xa5,len+4);
    REQUIRE((command(c,u,2,cy,h,s,len,dma,true)&0x2000)==0);
    for(unsigned i=0;i<len;i++) REQUIRE(ram[dma+i]==pattern(c*4+u,lba*256+i));
    REQUIRE(ram[dma-1]==0xa5 && ram[dma+len]==0xa5);
    REQUIRE(cpu.irq_pending&(1u<<(c?12:13)));
    printf("READ C%u U%u CHS=%u/%u/%u LBA=%u bytes=%u DMA=010000 W7=%04X IRQ=%u OK\n",c,u,cy,h,s,lba,len,controllers[c].regs[7],c?12:13);
}
int main(void) {
    tms99000_init(&cpu,ram,sizeof(ram)); ti990_mmu_init(&mmu,ram,sizeof(ram)); ti990_mmu_attach(&cpu,&mmu);
    memset(rom,0x5a,sizeof(rom)); ti990_mmu_set_boot_rom(&mmu,rom,true);
    REQUIRE(ti990_exfat_mount(&fs,block_read,block_write,NULL));
    REQUIRE(ti990_exfat_auto_attach(&fs)==8);
    for(unsigned c=0;c<2;c++) {
        ti990_ds10_init(&controllers[c],NULL,0,&mmu); ti990_ds10_set_cpu(&controllers[c],&cpu);
        REQUIRE(ti990_ds10_configure(&controllers[c],(uint16_t)(0xf800+c*32),(uint8_t)(c?12:13),true));
        REQUIRE(ti990_exfat_bind_bank(&banks[c],&fs,(uint8_t)(c*4),&controllers[c]));
        REQUIRE(ti990_mmu_add_io(&mmu,(uint16_t)(0xf800+c*32),16,ti990_ds10_io_read,ti990_ds10_io_write,&controllers[c]));
    }
    REQUIRE(!ti990_mmu_add_io(&mmu,0xf808,16,ti990_ds10_io_read,ti990_ds10_io_write,&controllers[0]));
    REQUIRE(!ti990_mmu_add_io(&mmu,0xfc00,16,ti990_ds10_io_read,ti990_ds10_io_write,&controllers[0]));
    REQUIRE(!ti990_ds10_configure(&controllers[1],0xf821,12,true));
    REQUIRE(!ti990_ds10_configure(&controllers[1],0xf820,0,true));
    for(unsigned c=0;c<2;c++) for(unsigned u=0;u<4;u++) {
        REQUIRE(controllers[c].geometry[u].cylinders==803);
        memset(ram+0x10000,0xa5,10);
        REQUIRE((command(c,u,0,0,0,0,6,0x10000,false)&0x2000)==0);
        static const uint8_t geometry[6]={0x1e,0x80,0x3d,0x00,0x9b,0x23};
        REQUIRE(!memcmp(ram+0x10000,geometry,6)); REQUIRE(ram[0x10006]==0xa5);
        printf("STORE_REGS C%u U%u 1E80 3D00 9B23 OK\n",c,u);
        expect_read(c,u,0,0,0,256); expect_read(c,u,802,18,60,256);
        expect_read(c,u,0,0,60,288); expect_read(c,u,0,18,60,512);
    }
    for(unsigned length=0;length<=8;length+=2) {
        memset(ram+0x14000,0xa5,12);
        REQUIRE(!(command(0,0,0,0,0,0,length,0x14000,false)&0x2000));
        unsigned actual=length<6?length:6;
        for(unsigned i=actual;i<12;i++) REQUIRE(ram[0x14000+i]==0xa5);
    }
    REQUIRE((cpu.irq_pending&0x3000)==0x3000);
    tms99000_set_irq(&cpu,12,false); REQUIRE(cpu.irq_pending&(1u<<13));
    printf("Independent IRQ12/IRQ13 pending bits OK\n");
    for(unsigned c=0;c<2;c++) for(unsigned u=0;u<4;u++) {
        unsigned global=c*4+u; uint8_t before[256],after[256];
        REQUIRE(ti990_exfat_ds10_read(&fs,(uint8_t)global,1,before));
        for(unsigned i=0;i<288;i++) ram[0x11000+i]=(uint8_t)(global+i+0x61);
        REQUIRE((command(c,u,3,0,0,2,288,0x11000,false)&0x2000)==0);
        REQUIRE(ti990_exfat_ds10_read(&fs,(uint8_t)global,1,after)); REQUIRE(!memcmp(before,after,256));
        memset(ram+0x12000,0,512);
        REQUIRE((command(c,u,2,0,0,2,512,0x12000,false)&0x2000)==0);
        REQUIRE(!memcmp(ram+0x12000,ram+0x11000,288));
        for(unsigned i=288;i<512;i++) REQUIRE(ram[0x12000+i]==0);
        printf("WRITE C%u U%u LBA=2 bytes=288; readback=512; zero-fill/neighbor-preserved OK\n",c,u);
    }
    unsigned before_reads=reads,before_writes=writes;
    REQUIRE(command(0,0,2,803,0,0,256,0x10000,false)&0x2000);
    REQUIRE(command(0,0,2,0,19,0,256,0x10000,false)&0x2000);
    REQUIRE(command(0,0,2,0,0,61,256,0x10000,false)&0x2000);
    REQUIRE(command(1,3,2,802,18,60,512,0x10000,false)&0x2000);
    REQUIRE(command(1,3,2,0,0,0,256,sizeof(ram)-128,false)&0x2000);
    REQUIRE(command(1,3,2,0,0,0,255,0x10000,false)&0x2000);
    REQUIRE(command(1,3,2,0,0,0,256,0x10001,false)&0x2000);
    REQUIRE(command(0,0,1,0,0,0,256,0x10000,false)&0x2000);
    REQUIRE(command(0,0,4,0,0,0,256,0x10000,false)&0x2000);
    REQUIRE(command(0,0,5,0,0,0,256,0x10000,false)&0x2000);
    for(unsigned select=0;select<16;select++) if(select!=1 && select!=2 && select!=4 && select!=8) {
        word(0xf80c,(uint16_t)(select<<8)); word(0xf802,0x0200); word(0xf80e,0);
        REQUIRE(controllers[0].regs[7]&0x2000);
    }
    REQUIRE(reads==before_reads && writes==before_writes);
    REQUIRE(ti990_ds10_set_unit(&controllers[1],2,&ti990_geometry_ds300,true,true));
    REQUIRE(command(1,2,3,0,0,0,256,0x10000,false)&0x2000);
    REQUIRE(ti990_ds10_set_unit(&controllers[1],2,&ti990_geometry_ds300,false,false));
    REQUIRE(command(1,2,2,0,0,0,256,0x10000,false)&0x2000);
    printf("Invalid CHS/range/DMA/select, missing/read-only unit and unsupported commands rejected OK\n");
    uint16_t saved_regs[8]; memcpy(saved_regs,controllers[0].regs,sizeof(saved_regs));
    memset(ram+0x13000,0xa5,512); fail_block=first_lba(5)+1;
    REQUIRE(command(1,1,2,0,0,0,512,0x13000,true)&0x2000);
    REQUIRE(!memcmp(saved_regs,controllers[0].regs,sizeof(saved_regs)));
    for(unsigned i=0;i<256;i++) REQUIRE(ram[0x13000+i]==pattern(5,i));
    for(unsigned i=256;i<512;i++) REQUIRE(ram[0x13000+i]==0xa5);
    fail_block=UINT32_MAX;
    printf("Injected second-sector read failure: first sector retained, no other-controller register change OK\n");
    fs.units[0].no_fat_chain=false;
    uint8_t chain[256],contiguous[256];
    REQUIRE(ti990_exfat_ds10_read(&fs,0,3,chain));
    fs.units[0].no_fat_chain=true;
    REQUIRE(ti990_exfat_ds10_read(&fs,0,3,contiguous)); REQUIRE(!memcmp(chain,contiguous,256));
    printf("FAT-chain resolution across a cluster boundary matches contiguous access OK\n");
    word(0xf810,0xabcd); REQUIRE(mmu.tiline_timeout); REQUIRE(ram[0xf810]==0);
    REQUIRE(tms99000_read_byte(&cpu,0xf810)==0); REQUIRE(mmu.tiline_timeout);
    REQUIRE(tms99000_read_byte(&cpu,0xff00)==0x5a); /* ROM, NOT a second disk alias */
    mmu.map_enabled=true; cpu.st=0x80; ram[0xf820]=0x77;
    REQUIRE(tms99000_read_byte(&cpu,0xf820)==0x77);
    word(0xf820,0x1234); REQUIRE(ram[0xf820]==0x12 && ram[0xf821]==0x34);
    mmu.map_enabled=false; cpu.st=0;
    printf("Unpopulated slot timeout, boot ROM, mapped user RAM isolation OK\n");
    malformed_unit=7; REQUIRE(!ti990_exfat_attach_unit(&fs,7,"DS10_7.DSK")); REQUIRE(!fs.units[7].mounted);
    REQUIRE(!ti990_exfat_attach_unit(&fs,7,"X")); /* longer directory names must not overread target */
    malformed_unit=-1; REQUIRE(ti990_exfat_attach_unit(&fs,7,"DS10_7.DSK"));
    REQUIRE(!ti990_exfat_bind_bank(&banks[1],&fs,5,&controllers[1]));
    printf("Malformed/unsupported header and invalid bank rejected OK\n");
    printf("PASS native dual TILINE: %u checks, eight synthetic DS300 media, %u block reads, %u block writes\n",checks,reads,writes);
    return 0;
}
