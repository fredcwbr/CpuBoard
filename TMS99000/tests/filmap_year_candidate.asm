* EXPERIMENTAL FILMAP current-date year/exit, >25C4..>25DF: 28 bytes.
* Not an installer. No new storage, SVC block or workspace allocation.
* Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors.
* Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
* R1 points at full-year/day/time buffer; R5 existing two-digit helper;
* R6 append cursor; R7 points at year-leading space in original template.
* Companion edits: template >24E4 '9'->'.'; no-date >2562 CLR R0/NOP
* and >2566 jump ->>25D8. Unchanged month/day helper clears R0 before
* dated fallthrough, so R4 can hold remainder without changing return status.
* Existing common prologue saves R4; exit restores it. No input R4 contract.
* The century helper's temporary separator is overwritten, not retained.
       AORG >25C4
       MOVB *R7+,*R6+
       MOV  *R1,R9
       CLR  R8
       DIV  @>2520,R8
       MOV  R9,R4
       BL   *R5
       DEC  R6
       MOV  R4,R8
       BL   *R5
EXIT   MOV  R6,@>FFFC(R10)
       B    @>1066
       END
