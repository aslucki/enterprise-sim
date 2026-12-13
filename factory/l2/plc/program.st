(* Line L2, gear motors: five stations in a row on one belt, one unit at each.

   Every station holds its unit with a blade stop for its process time and lets it go when the next
   station is empty. The last one is the tester: a unit it reads as bad is pushed off into the bin.

   State of a station: 0 waiting for a unit, 1 working, 2 finished and waiting for the next station,
   3 faulty. Set Fault<n> to stop station n; set Halt to stop feeding. *)

FUNCTION_BLOCK Station
  VAR_INPUT
    Eye : BOOL;        (* a unit stands at the blade *)
    NextEmpty : BOOL;
    Fault : BOOL;
    Duration : TIME;
  END_VAR
  VAR_OUTPUT
    Blade : BOOL := TRUE;
    State : INT;
    Light : INT;
    Cycles : DINT;
    Released : BOOL;   (* true for one scan as the station becomes empty *)
  END_VAR
  VAR
    Work : TON;
    Clear : TON;
    Leaving : BOOL;
    Done : BOOL;
  END_VAR

  Released := FALSE;
  Work(IN := Eye AND NOT Fault AND NOT Leaving AND NOT Done, PT := Duration);
  IF Work.Q THEN
    Done := TRUE;
    Cycles := Cycles + 1;
  END_IF;
  IF Done AND NextEmpty AND NOT Fault THEN
    Done := FALSE;
    Leaving := TRUE;
  END_IF;
  (* The blade stays down until the unit's tail has passed it. *)
  Clear(IN := Leaving AND NOT Eye, PT := T#500ms);
  IF Clear.Q THEN
    Leaving := FALSE;
    Released := TRUE;
  END_IF;
  Blade := NOT Leaving;

  IF Fault THEN
    State := 3;
    Light := 4;
  ELSIF Done THEN
    State := 2;
    Light := 4;
  ELSIF Eye AND NOT Leaving THEN
    State := 1;
    Light := 1;
  ELSE
    State := 0;
    Light := 2;
  END_IF;
END_FUNCTION_BLOCK

PROGRAM Main
  VAR_INPUT
    Halt : BOOL;
    Fault1, Fault2, Fault3, Fault4, Fault5 : BOOL;
    Eye1, Eye2, Eye3, Eye4, Eye5, EyeReject : BOOL;
    Fed : DINT;
    Result : DINT;     (* what the tester read: 1 good, 2 bad *)
    Good : INT;
    Rejected : INT;
  END_VAR
  VAR_OUTPUT
    Feed : BOOL;
    Stop1, Stop2, Stop3, Stop4, Stop5 : BOOL;
    Light1, Light2, Light3, Light4, Light5 : INT;
    State1, State2, State3, State4, State5 : INT;
    Push : BOOL;
    Tested : DINT;
    Failed : DINT;
  END_VAR
  VAR
    S1, S2, S3, S4, S5 : Station;
    Busy1, Busy2, Busy3, Busy4, Busy5 : BOOL;  (* a unit is at the station or on its way there *)
    FedBefore : DINT;
    BadUnit : BOOL;                            (* the unit that just left the tester is to be pushed off *)
    Seen : R_TRIG;
    Coming : BOOL;
    Travel : TON;                              (* from the reject sensor to the middle of the pusher *)
    Pushing : TP;
    Pushed : F_TRIG;
  END_VAR

  (* One new unit whenever the first station is free. *)
  IF Fed <> FedBefore THEN
    FedBefore := Fed;
    Busy1 := TRUE;
  END_IF;
  Feed := NOT Busy1 AND NOT Halt;

  S1(Eye := Eye1, NextEmpty := NOT Busy2, Fault := Fault1, Duration := ProcessTime1);
  IF S1.Released THEN Busy1 := FALSE; END_IF;
  IF NOT S1.Blade THEN Busy2 := TRUE; END_IF;

  S2(Eye := Eye2, NextEmpty := NOT Busy3, Fault := Fault2, Duration := ProcessTime2);
  IF S2.Released THEN Busy2 := FALSE; END_IF;
  IF NOT S2.Blade THEN Busy3 := TRUE; END_IF;

  S3(Eye := Eye3, NextEmpty := NOT Busy4, Fault := Fault3, Duration := ProcessTime3);
  IF S3.Released THEN Busy3 := FALSE; END_IF;
  IF NOT S3.Blade THEN Busy4 := TRUE; END_IF;

  S4(Eye := Eye4, NextEmpty := NOT Busy5, Fault := Fault4, Duration := ProcessTime4);
  IF S4.Released THEN Busy4 := FALSE; END_IF;
  IF NOT S4.Blade THEN Busy5 := TRUE; END_IF;

  (* The tester waits until the previous reject is out of the way. *)
  S5(Eye := Eye5, NextEmpty := NOT BadUnit, Fault := Fault5, Duration := ProcessTime5);
  IF S5.Released THEN
    Busy5 := FALSE;
    Tested := Tested + 1;
    IF Result = 2 THEN
      BadUnit := TRUE;
      Failed := Failed + 1;
    END_IF;
  END_IF;

  Seen(CLK := EyeReject AND BadUnit);
  IF Seen.Q THEN Coming := TRUE; END_IF;
  Travel(IN := Coming, PT := T#900ms);
  Pushing(IN := Travel.Q, PT := T#1500ms);
  Push := Pushing.Q;
  Pushed(CLK := Pushing.Q);
  IF Pushed.Q THEN
    BadUnit := FALSE;
    Coming := FALSE;
  END_IF;

  Stop1 := S1.Blade; Stop2 := S2.Blade; Stop3 := S3.Blade; Stop4 := S4.Blade; Stop5 := S5.Blade;
  Light1 := S1.Light; Light2 := S2.Light; Light3 := S3.Light; Light4 := S4.Light; Light5 := S5.Light;
  State1 := S1.State; State2 := S2.State; State3 := S3.State; State4 := S4.State; State5 := S5.State;
END_PROGRAM
