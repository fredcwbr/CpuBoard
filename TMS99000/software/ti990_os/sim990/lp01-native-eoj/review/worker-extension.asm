* Offline extension only; external native references are absolute.
* TI original code; new work assisted by Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
* RORG object must be placed by a real reviewed native link/layout.
       RORG 0
START
       CLR @SEEN
       CLR @TRIED
       B @>095A
FIRST
       MOVB @>0004(R1),R0
       ANDI R0,>2000
       JEQ MORE
       SETO @SEEN
       B @>0680
MORE
       B @>0A34
LAST
       MOV @>08B4,R0
       JNE RETRY
       SETO @SEEN
       B @>0680
RETRY
       B @>0AD8
ICLOSE
       BL *R10
       DATA >0A0E,ICFAIL
       B @>0680
ICFAIL
       SOC @>0624,@>0004(R9)
       B @>0680
FINAL
       MOV @SEEN,R0
       JEQ CLOSE
       MOV @ENABLE,R0
       JEQ CLOSE
       MOV @>0004(R9),R0
       ANDI R0,>3700
       JNE CLOSE
       CLR R0
       MOVB @>0003(R2),R0
       SRL R0,8
       C @LUNO,R0
       JNE CLOSE
       MOV @TRIED,R0
       JNE CLOSE
       SETO @TRIED
       MOVB @EOFOP,@>0002(R2)
       BL *R10
       DATA >0C0A,EOFAIL
       B @CLOSE
EOFAIL
       SOC @>0626,@>0004(R9)
CLOSE
       B @>09E0
SEEN
       DATA >0000
TRIED
       DATA >0000
ENABLE
       DATA >0000
LUNO
       DATA >FFFF
EOFOP
       DATA >0D00
       END
