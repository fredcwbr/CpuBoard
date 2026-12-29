/* Opt-in LPDSR parallel adapter, not a hardware-fidelity claim.
 * Included only by simio.c with SIM990_LP01_CANDIDATE defined.
 * Credits: TI LPDSR; Dave Pitts sim990; Frederico Carlos Wilhelms evidence;
 * Academia Co-scientist / Academia.edu, GPT-6.1 Sol implementation.
 */
static void lp01_refresh(unsigned level) {
    int k;
    for(k=0;k<devcnt;k++)
        if(devices[k].type==PRINTER && devices[k].intlvl==level &&
           devices[k].intenabled && devices[k].lp01.pending) {
            geninterrupt(level);return;
        }
    clrinterrupt(level);
}
static void lp01_event(Device *d) {
    d->lp01.generation++;
    d->lp01.pending=1;
    if(d->intenabled) geninterrupt(d->intlvl);
}
/* Snapshot the serviced generation at real CPU vector dispatch. A completion
 * after this point must survive acknowledgment of the earlier generation.
 * Only currently pending enabled printers are marked as being serviced. */
static void lp01_irq_taken(unsigned level) {
    for(int k=0;k<devcnt;k++) if(devices[k].type==PRINTER &&
        devices[k].intlvl==level && devices[k].intenabled) {
        if(devices[k].lp01.pending) {
            devices[k].lp01.serviced=devices[k].lp01.generation;
            devices[k].lp01.servicing=1;
        } else {
            devices[k].lp01.servicing=0;
        }
    }
}
/* Non-destructive CRU TB probe for parallel LP windows.
 * Verified against DX10 GEN990 S300D TABLE/PCM: PCM loads R12 = base + >001E
 * (CRU bit 15) and executes TB 0 / JNE PCM30. Bit 15 reports (intenabled &&
 * pending) without consuming state so disabled printers never steal dispatch. */
static void lp01_tb_bit(Device *d,unsigned bit) {
    if(bit==13) {
        if(d->lp01.busy || d->lp01.fault) SET_EQ;
        else CLR_EQ;
    } else if(bit==15) {
        if(d->intenabled && d->lp01.pending) SET_EQ;
        else CLR_EQ;
    } else if(bit==11 || bit==14) {
        SET_EQ;
    } else {
        CLR_EQ;
    }
}
static void lp01_sbo(Device *d,unsigned bit) {
    if(bit==14) {
        int was=d->intenabled;d->intenabled=1;
        if(!was && !d->lp01.busy && !d->lp01.fault && !d->lp01.pending) lp01_event(d);
        else if(d->lp01.pending) geninterrupt(d->intlvl);
        return;
    }
    if(bit!=d->lp01.width || !d->lp01.valid || !d->lp01.armed) return;
    d->lp01.armed=0;
    /* Candidate policy: accept on the low-to-high strobe edge; retain every
       recovered byte (including CR/LF/FF and high-bit bytes) in the host file. */
    if(!d->fd || d->fd==DEV_NULL || fputc(TOEBCDIC(d->lp01.data),d->fd)==EOF) {
        d->lp01.fault=1;return;
    }
    d->lp01.accepted++;
    d->lp01.valid=0;d->lp01.busy=0;
    lp01_event(d);
}
static void lp01_sbz(Device *d,unsigned bit) {
    if(bit==15) {
        if(!d->lp01.servicing || d->lp01.generation==d->lp01.serviced)
            d->lp01.pending=0;
        d->lp01.servicing=0;
        lp01_refresh(d->intlvl);
    } else if(bit==14) {
        d->intenabled=0;lp01_refresh(d->intlvl);
    } else if(bit==d->lp01.width && d->lp01.valid) d->lp01.armed=1;
}
static void lp01_ldcr(Device *d,unsigned count,unsigned wire) {
    if((count!=7 && count!=8) || d->lp01.busy || d->lp01.fault) return;
    d->lp01.width=count;d->lp01.data=(~wire)&((1u<<count)-1);
    d->lp01.valid=1;d->lp01.busy=1;d->lp01.armed=0;
}
