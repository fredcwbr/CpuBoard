* Experimental same-footprint TINFO year/tail replacement, NOT installer.
* Frederico Carlos Wilhelms; original system: TI / Dave Pitts/contributors.
* Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
* Input: private formatter workspace; R1 length byte, R6 append cursor,
* R7 points to leading-year space. SVC >03 buffer year at >261A, day >261C.
* Reuse existing SVC >0A block >2694. Restore its Julian-day result before
* tail output. No new data/workspace and no use of zero-filled spare space.
* 78-byte original interval >258A..>25D7 only. Early no-date branch must be
* retargeted from >259E to NODATE; external entry/control references require
* separate review. Absolute address operands require explicit MPI relocation.
       AORG >258A
       MOVB *R7,*R6+
       MOV  @>261A,R0
       XOP  @>2694,15
       LI   R8,>2698
       MOVB *R8+,*R6+
       MOVB *R8+,*R6+
       MOVB *R8+,*R6+
       MOVB *R8+,*R6+
       INC  R6
       MOV  @>261C,R0
       XOP  @>2694,15
NODATE DEC  R6
       MOVB @>2626,*R6+
       MOVB @>2632,*R6+
       LI   R8,>2699
SKIP   CB   @>2626,*R8
       JNE  COPY
       INC  R8
       JMP  SKIP
COPY   MOVB *R8+,*R6+
       CI   R8,>269C
       JL   COPY
       MOVB @>2633,*R6+
       S    R1,R6
       DEC  R6
       SWPB R6
       MOVB R6,*R1
       RTWP
       END
