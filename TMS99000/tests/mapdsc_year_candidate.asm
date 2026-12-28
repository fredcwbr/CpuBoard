* EXPERIMENTAL MAPDSC current-date year/exit, >2B88..>2BA3: 28 bytes.
* Same algorithm as reviewed MPF tail; native MD is task >22, not >38.
* No new storage/workspace/shared helper. Companion no-date >2B26
* clears R0 and jumps to >2B9C; template >2AA8 becomes period.
* Unchanged month/day helper clears R0; common prologue preserves R4.
* Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors.
* Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
       AORG >2B88
       MOVB *R7+,*R6+
       MOV  *R1,R9
       CLR  R8
       DIV  @>2AE4,R8
       MOV  R9,R4
       BL   *R5
       DEC  R6
       MOV  R4,R8
       BL   *R5
EXIT   MOV  R6,@>FFFC(R10)
       B    @>1066
       END
