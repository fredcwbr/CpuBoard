       IDENTIFICATION DIVISION.
       PROGRAM-ID. CL3.
       ENVIRONMENT DIVISION.
       CONFIGURATION SECTION.
       SOURCE-COMPUTER. TI-990.
       OBJECT-COMPUTER. TI-990.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT RPT ASSIGN TO OUTPUT,
               "SYS300.CBLTEST.COUT"
               ORGANIZATION IS SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  RPT LABEL RECORDS ARE STANDARD.
       01  RPT-REC.
           03 RPT-CC PIC X.
           03 RPT-BODY PIC X(63).
       WORKING-STORAGE SECTION.
       01  WL PIC 9(3) VALUE 1.
       01  WP PIC 9 VALUE 1.
       01  WK PIC 9 VALUE 1.
       01  WCONT.
           03 F1 PIC X(5) VALUE "CONT ".
           03 WC-NUM PIC 9(3).
           03 F2 PIC X(2) VALUE ": ".
           03 WC-TXT PIC X(53).
       01  WPAG.
           03 F3 PIC X(5) VALUE "PAGE ".
           03 WP-NUM PIC 9.
           03 F4 PIC X(6) VALUE " LINE ".
           03 WP-LN PIC 99.
           03 F5 PIC X(2) VALUE ": ".
           03 WP-TXT PIC X(47).
       01  WTXT PIC X(53).
       PROCEDURE DIVISION.
       MAIN-P.
           OPEN OUTPUT RPT.
           MOVE 1 TO WK.
           PERFORM CONT-P VARYING WL FROM 1 BY 1
               UNTIL WL > 120.
           PERFORM PG-P VARYING WP FROM 1 BY 1
               UNTIL WP > 3.
           CLOSE RPT.
           DISPLAY "COBOL_LOREM_210_OK".
           STOP RUN.
       PICK-TXT.
           IF WK = 1
               MOVE "LOREM IPSUM DOLOR SIT AMET, CONSECTETUR ELIT."
                   TO WTXT.
           IF WK = 2
               MOVE "SED DO EIUSMOD TEMPOR INCIDIDUNT UT LABORE."
                   TO WTXT.
           IF WK = 3
               MOVE "UT ENIM AD MINIM VENIAM, QUIS NOSTRUD."
                   TO WTXT.
           ADD 1 TO WK.
           IF WK > 3 MOVE 1 TO WK.
       CONT-P.
           PERFORM PICK-TXT.
           MOVE " " TO RPT-CC.
           MOVE WL TO WC-NUM.
           MOVE WTXT TO WC-TXT.
           MOVE WCONT TO RPT-BODY.
           WRITE RPT-REC.
       PG-P.
           MOVE 1 TO WK.
           PERFORM PGLN-P VARYING WL FROM 1 BY 1
               UNTIL WL > 30.
       PGLN-P.
           PERFORM PICK-TXT.
           IF WL = 1
               MOVE "1" TO RPT-CC
           ELSE
               MOVE " " TO RPT-CC.
           MOVE WP TO WP-NUM.
           MOVE WL TO WP-LN.
           MOVE WTXT TO WP-TXT.
           MOVE WPAG TO RPT-BODY.
           WRITE RPT-REC.
