* Offline extension only; external native references are absolute.
* TI original code; new work assisted by Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
* RORG object must be placed by a real reviewed native link/layout.
       RORG 0
LPEND
       MOV @ENABLE,R5
       JEQ LEGACY
       C @CB,R4
       JNE LEGACY
       LI R7,FRAME
       LI R5,>0008
       B @>5F7A
LEGACY
       CLR R5
       B @>5F76
ENABLE
       DATA >0000
CB
       DATA >FFFF
FRAME
       BYTE >0A,>0C,>0C,>0C,>0C,>0C,>0C,>0A
       END
