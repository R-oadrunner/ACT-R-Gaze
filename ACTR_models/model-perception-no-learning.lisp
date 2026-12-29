(clear-all)

(turn-off-act-r-output)

;; function to determine center of screen
(defun middle (x1 x2)
    (+ x1 (/(- x2 x1)2)))

;; function to determine x coordinate of correct object (given pupil offset).
;; (defun object-coordinates-x (x-offset x-center)
;;     (+ (- x-center 0.5) (* x-offset 47.5)))

(defun object-coordinates-x (x-offset x-center)
  (let ((x-offset-adapt
          (case x-offset
            (-14 -7)
            (-12 -5)
            (-11 -5)
            (-8  -3)
            (-4  -1)
            (0    0)
            (5    3)
            (8    5)
            (9    5)
            (11   7)
            (otherwise x-offset))))
    (+ (- x-center 0.5)
       (* x-offset-adapt 47.5))))


;; sample value for noise around object
(defun sample-normal (mu sigma)
  (let* ((u1 (max 1e-10 (random 1.0d0)))
         (u2 (random 1.0d0))
         (z (* (sqrt (* -2.0d0 (log u1)))
               (cos (* 2.0d0 pi u2)))))
    (+ mu (* sigma z)))) 

;; function to determine y coordinate of correct object (given pupil offset)
(defun object-coordinates-y (y-offset y-center)
    (+ y-center (* (round (/ y-offset 3)) 55)))

;; function to update search area after retrieval: "Updates a search boundary depending on the direction of the offset."
;; "If OFFSET-CURRENT is smaller than OFFSET-RETRIEVED, return the updated search maximum."
(defun update-search-max (offset-current offset-retrieved object-retrieved search-max)  
  (if (< offset-current offset-retrieved)
      (min object-retrieved search-max)
      search-max))

;; "If OFFSET-CURRENT is greater than OFFSET-RETRIEVED, return the updated search minimum."
(defun update-search-min (offset-current offset-retrieved object-retrieved search-min)
  (if (> offset-current offset-retrieved)
      (max object-retrieved search-min)
      search-min))


;; speach output for reports
(defun windows-speak-german (text)
  (sb-ext:run-program
   "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
   (list "-Command"
         (format nil
                 "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('~a')"
                 text))
   :wait nil))

(defun windows-speak-subject-always (text)
  (sb-ext:run-program
   "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
   (list
    "-Command"
    (format nil
            "Add-Type -AssemblyName System.Speech;
             $speak = New-Object System.Speech.Synthesis.SpeechSynthesizer;
             $speak.SelectVoice('Microsoft Hazel Desktop');
             $speak.Speak('~a')"
            text))
   :wait nil))

(defun windows-speak-confederate-always (text)
  (sb-ext:run-program
   "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
   (list
    "-Command"
    (format nil
            "Add-Type -AssemblyName System.Speech;
             $speak = New-Object System.Speech.Synthesis.SpeechSynthesizer;
             $speak.SelectVoice('Microsoft David Desktop');
             $speak.Speak('~a')"
            text))
   :wait nil))


(defparameter *include-vocal* t) ;; t if audio output wanted, otherwise nil


;; ;; mean and sd
;; (defparameter *SDX* #(10 20 30 40 50))
;; (defparameter *SDY* #(10 20 30 40 50))

;; ;; sample a value of a vector
;; (defun random-elt (v)
;;   (aref v (random (length v))))

;; (random-elt *v*)



;; (defparameter *sd-y* 5) ;; sd
;; (defparameter *sd-x* 10) ;; sd

;; (defparameter *mean-y-min* 5) ;; mean
;; (defparameter *mean-y-max* 10) ;; mean
;; (defparameter *mean-x-inside* 5) ;; mean
;; (defparameter *mean-x-outside* 10) ;; mean


(defparameter *sd-y* (sample-normal 5 1)) ;; sd
(defparameter *sd-x* (sample-normal 10 2)) ;; sd

(defparameter *mean-y-min* (sample-normal 53 2)) ;; mean (53)
(defparameter *mean-y-max* (sample-normal 60 3)) ;; mean (60)
(defparameter *mean-x-inside* (sample-normal 100 7)) ;; mean (97)
(defparameter *mean-x-outside* (sample-normal 113 5)) ;; mean (113)



(defun windows-speak-subject (text)
    (when *include-vocal*
        (sb-ext:run-program
        "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
        (list
            "-Command"
            (format nil
                    "Add-Type -AssemblyName System.Speech;
                    $speak = New-Object System.Speech.Synthesis.SpeechSynthesizer;
                    $speak.SelectVoice('Microsoft Hazel Desktop');
                    $speak.Speak('~a')"
                    text))
        :wait nil)))

(defun windows-speak-confederate (text)
    (when *include-vocal*
        (sb-ext:run-program
        "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
        (list
        "-Command"
        (format nil
                "Add-Type -AssemblyName System.Speech;
                $speak = New-Object System.Speech.Synthesis.SpeechSynthesizer;
                $speak.SelectVoice('Microsoft David Desktop');
                $speak.Speak('~a')"
                text))
        :wait nil)))


;; Find voices:
;; Enter in Terminal:

;;PS C:\Users\rebew> Add-Type -AssemblyName System.Speech
;;PS C:\Users\rebew> $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
;;PS C:\Users\rebew> $s.GetInstalledVoices().VoiceInfo | Format-Table Name, Culture, Gender

;;Microsoft Hedda Desktop
;;Microsoft Hazel Desktop
;;Microsoft David Desktop
;;Microsoft Zira Desktop

;; clean words
(defun clean-words (s)
  (remove-if-not #'alpha-char-p s))

(define-model model-none

    (sgp
        ;;:v t ;; Verbose mode: Enables more detailed output during model execution (t / nil)
        ;; War "perception/model-output.lisp" - relativ zu ACT-R/perception/

        ;; log_run_start() bereits den Zeitstempel-Header schreibt.
        :v "perception/model-output.lisp" ;; Saves output in file (instead of model trace in console)
        :trace-detail low ;; Trace detail level: Sets the level of detail in the execution trace - 'high' provides comprehensive information about the model's behaviour
        :show-focus t ;; Show current focus: Displays the current focus in the execution trace.
        :egs 0.4 ;; Expected Gain Noise: Adds stochastic noise to production selection (utility) - higher values increase variability in choosing between productions (a value of 0 results in deterministic selection)
        :esc t ;; Enable subsymbolic computations: Activates ACT-R's subsymbolic mechanisms, including utility-based conflict resolution and other subsymbolic processes
        :ul t ;; Utility learning: Enables learning of production utilities based on received rewards during model execution
        :ult nil ;; Utility learning trace: Displays detailed information about utility updates and learning calculations in the execution trace
        :syllable-rate 0.3 ;; how much time is needed per syllable (to adjust speed of vocal output processing)
        :dat 0.05 ;; general speed of production executions - 0.05 is default
        :ans 5.5 ;;  Activation Noise S
        :act nil ;; Activation Trace
        :bll 0.5 ;; Base level learning (0.5 recommended) - determines learning and decay
        :mp nil ;;2.0 ;; The mismatch penalty parameter controls whether the partial matching system is enabled, and if so, specifies the value of the penalty parameter, P, in the activation equation.
        :ms nil ;;1.0 ;; The maximum similarity. This is the default similarity value between items which are chunk-slotequal. It can be set to any number and defaults to 0.0.
    )

    (chunk-type goal 
        state 
        intention 
        decision
        screen-right 
        screen-left 
        screen-up 
        screen-down 
        screen-center-x 
        screen-center-y
        eye-center-x
        eye-center-y
        target-item
        target-x
        target-y
        feedback-mode
    )

    (chunk-type belief 
        pupil-x
        pupil-y
        pupil-offset-x
        pupil-offset-y
        correct
        correct-item
        correct-x
        correct-y
        search-x-min
        search-x-max
        search-y-min
        search-y-max
        possible-item
        possible-x
        possible-y
    )

    (add-dm
        (start isa goal state detect-borders)
        (detect-borders)
        (border1)
        (border2)
        (border3)
        (border4)
        (center)
        (estimate-gaze)
        (search-object)
        (report-decision)
        (get-feedback)
        (show-target)
        (show-target-find)
        (show-target-attend)
        (retrieval)
        (search)

        (dog)
        (cat)
        (elephant)
        (horse)
        (goldfish)
        (dolphin)
        (crab)
        (jellyfish)
        (hummingbird)
        (eagle)
        (pigeon)
        (bat)

        (apple)
        (pineapple)
        (pear)
        (strawberry)
        (carrot)
        (lettuce)
        (cucumber)
        (broccoli)
        (bread)
        (croissant)
        (bagel)
        (cookie)

        (plate)
        (glass)
        (pot)
        (cup)
        (towels)
        (hairdryer)
        (hairbrush)
        (mirror)
        (lamp)
        (table)
        (television)
        (armchair)
    )


    (define-chunks none yes_no yes_no_object)

    (goal-focus start)

    
    ;;*************************************************************************
    ;;
    ;; Encode Walls / Borders
    ;;
    ;;*************************************************************************

    (p border0
        =goal>
            ISA			    goal
            state   	    detect-borders
            intention	    nil
    ==>
        +visual-location>
            color		    black
            kind		    line
            value		    0
            screen-x	    highest
        =goal>		
            intention	    border1
    )

    (p border1
        =goal>
            ISA			    goal
            state   	    detect-borders
            intention	    border1
        =visual-location>
            screen-x        =x 
    ==>
        +visual-location>
            color		    black
            kind		    line
            value		    0
            screen-x	    lowest
        =goal>	
            intention	    border2
            screen-right    =x 
    )

    (p border2
        =goal>
            ISA			goal
            state   	detect-borders
            intention	border2
        =visual-location>
            screen-x    =x
    ==>
        +visual-location>
            color		black
            kind		line
            value		90
            screen-y	lowest
        =goal>		
            intention	border3
            screen-left	=x
    )

    (p border3
        =goal>
            ISA			goal
            state   	detect-borders
            intention	border3
        =visual-location>
            screen-y    =y
    ==>
        +visual-location>
            color		black
            kind		line
            value		90
            screen-y	highest
        =goal>	
            intention	border4
            screen-up   =y
    )

    (p border4
        =goal>
            ISA         	goal
            state       	detect-borders
            intention		border4
        =visual-location>
            screen-y	=y
    ==>
        =goal>
            intention       center 
            screen-down		=y
    )

    (p center
        =goal>
            ISA         	goal
            state       	detect-borders
            intention		center
            screen-right    =right
            screen-left     =left
            screen-up       =up
            screen-down     =down
    ==>
        !bind!	=x-center (middle =left =right)
	    !bind!	=y-center (middle =up 	=down)

        =goal>
            state           estimate-gaze
            intention       nil
            screen-center-x	=x-center
            screen-center-y	=y-center
        -visual-location>
    )


    ;;*************************************************************************
    ;;
    ;; Find Eye and Pupil
    ;;
    ;;*************************************************************************


    (p find-eye
        =goal>
            isa             goal
            state           estimate-gaze
            eye-center-x    nil
            eye-center-y    nil
        ?visual-location>
            state           free
            buffer          empty
    ==>
        +visual-location>
            kind            image
            value           "eye"
    )


 
    (p center-eye
        =goal>
            isa             goal
            state           estimate-gaze
            eye-center-x    nil
            eye-center-y    nil
        =visual-location>
            kind            image
            screen-x	    =x
            screen-y	    =y
    ==>
        =goal>
            eye-center-x    =x
            eye-center-y    =y
        -visual-location>
    )

    (p find-pupil
        =goal>
            isa                 goal
            state               estimate-gaze
            eye-center-x        =x
            eye-center-y        =y
        ?imaginal>
            buffer              empty
            state               free
        ?visual-location>
            state               free
            buffer              empty   
    ==>
        +visual-location>
            kind                oval
            color               black
    )

    ;;*************************************************************************
    ;;
    ;; Between Trials: Just focus the pupil of the other person
    ;;
    ;;*************************************************************************


    (p attend-pupil-rest
        =goal>
            isa                 goal
            state               estimate-gaze
            eye-center-x        =x-center
            eye-center-y        =y-center
        
        !bind!                  =x-cut-high (+ =x-center 1)
        !bind!                  =y-cut-high (+ =y-center 1)
        !bind!                  =x-cut-low (- =x-center 1)
        !bind!                  =y-cut-low (- =y-center 1)
        
        =visual-location>
            kind                oval
            color               black
            <= screen-x	        =x-cut-high
            <= screen-y	        =y-cut-high
            >= screen-x	        =x-cut-low
            >= screen-y	        =y-cut-low
        ?visual>
            state               free
    ==>

        +visual>
            cmd                 move-attention
            screen-pos          =visual-location
    )

    (spp attend-pupil-rest :u 10)

    ;;*************************************************************************
    ;;
    ;; Trial Specific: Estimate Gaze
    ;;
    ;;*************************************************************************


    


    (p attend-pupil-trial
        =goal>
            isa                 goal
            state               estimate-gaze
            eye-center-x        =x-center
            eye-center-y        =y-center
        =visual-location>
            kind                oval
            color               black
            screen-x	        =x
            screen-y	        =y
        ?visual>
            state               free
        ?imaginal>
            buffer              empty
    ==>
        !bind!                  =x-offset (- (- =x =x-center) 1)
        !bind!                  =y-offset (- (- =y =y-center) 0)
        +visual>
            cmd                 move-attention
            screen-pos          =visual-location
        +imaginal>
            isa                 belief
            pupil-x             =x
            pupil-y             =y
            pupil-offset-x      =x-offset
            pupil-offset-y      =y-offset
        ;;-retrieval>
        
    )


    ;; calculate area with possible items

    (p range-around-pupil-bottom
        =goal>
            isa                 goal
            state               estimate-gaze
            eye-center-x        =x-center
            eye-center-y        =y-center
        =imaginal>            
            pupil-offset-x      =x-offset
            pupil-offset-y      =y-offset
            search-x-min        nil
            search-x-max        nil
            search-y-min        nil
            search-y-max        nil
        ?visual>
            state               free
    ==>
        !bind!                  =x-disp (+ *mean-x-inside* 0)
        !bind!                  =x-object (object-coordinates-x =x-offset =x-center) ;; correct x-position of actual object
        !bind!                  =y-object (object-coordinates-y =y-offset =y-center) ;; correct y-position of actual object
        ;;!bind!                  =y-min (- =y-object (sample-normal 42.18 10)) ;; y-range
        !bind!                  =y-min (- =y-object (sample-normal *mean-y-min* *sd-y*)) ;; y-range
        !bind!                  =y-max (+ =y-object (sample-normal *mean-y-max* *sd-y*)) ;; y-range
        !bind!                  =x-min (- =x-object (if (> =x-offset 0) (sample-normal *mean-x-inside* *sd-x*) (sample-normal *mean-x-outside* *sd-x*))) ;; x-range
        !bind!                  =x-max (+ =x-object (if (> =x-offset 0) (sample-normal *mean-x-outside* *sd-x*) (sample-normal *mean-x-inside* *sd-x*))) ;; x-range
        =imaginal>            
            pupil-offset-x      =x-offset
            pupil-offset-y      =y-offset
            search-x-min        =x-min
            search-x-max        =x-max
            search-y-min        =y-min
            search-y-max        =y-max
        -retrieval>
        =goal>
    )

    ;;(spp range-around-pupil-bottom-left  :u 1.3)





    ;; ;; retrieve previous chunks with known pupil-object association (to reduce possibilities)
    ;; (p retrieve-pupil-detailed
    ;;     =goal>
    ;;         isa                 goal
    ;;         state               estimate-gaze
    ;;         intention           nil
    ;;         decision            nil ;; final decision (after successful retrieval) has not been made yet
    ;;     =imaginal>
    ;;         isa                 belief
    ;;         pupil-x             =x
    ;;         pupil-y             =y
    ;;         pupil-offset-x      =x-offset
    ;;         pupil-offset-y      =y-offset
    ;;         search-x-min        =x-min
    ;;         search-x-max        =x-max
    ;;         search-y-min        =y-min
    ;;         search-y-max        =y-max
    ;;     ?retrieval>
    ;;         state               free
    ;;         buffer              empty
    ;; ==>
    ;;     +retrieval>
    ;;         ISA                 belief
    ;;         pupil-offset-x      =x-offset
    ;;         pupil-offset-y      =y-offset
    ;;         - correct-x         nil
    ;;         - correct-y         nil
    ;;     =imaginal>
    ;;     -visual-location>
    ;;     =goal>
    ;;         intention           retrieval
    ;; ) 

    ;; ;; if exact pupil x and y is retreived, then object position is used
    ;; (p retrieve-pupil-successful-exact
    ;;     =goal>
    ;;         isa                 goal
    ;;         state               estimate-gaze
    ;;         intention           retrieval
    ;;     =imaginal>
    ;;         pupil-offset-x      =x-offset
    ;;         pupil-offset-y      =y-offset
    ;;     =retrieval>
    ;;         ISA                 belief
    ;;         pupil-offset-x      =x-offset
    ;;         pupil-offset-y      =y-offset
    ;;         correct-x           =x
    ;;         correct-y           =y
    ;;     ?visual-location>
    ;;         state               free
    ;; ==>
    ;;     !output!                (Retrieval successful! =x-offset =x-offset =y-offset =y-offset)
    ;;     +visual-location>
    ;;         kind                image
    ;;         screen-x            =x
    ;;         screen-y            =y
    ;;     =imaginal>
    ;;         possible-x          =x
    ;;         possible-y          =y
    ;;         search-x-min        =x
    ;;         search-x-max        =x
    ;;         search-y-min        =y
    ;;         search-y-max        =y
    ;;     -visual>
    ;;     =goal>            
    ;;         intention           search
    ;;         decision            t
    ;; )  
    ;; (spp retrieve-pupil-successful-exact :u 10) ;; higher utility if correct position is retreived


    

    ;; if not exact pupil x and y is retreived, then search area is updated
    ;; (p retrieve-pupil-successful-something
    ;;     =goal>
    ;;         isa                 goal
    ;;         state               estimate-gaze
    ;;         intention           retrieval
    ;;     =imaginal>
    ;;         pupil-offset-x      =x-offset-current
    ;;         pupil-offset-y      =y-offset-current
    ;;         search-x-min        =x-min
    ;;         search-x-max        =x-max
    ;;         search-y-min        =y-min
    ;;         search-y-max        =y-max
    ;;     =retrieval>
    ;;         ISA                 belief
    ;;         pupil-offset-x      =x-offset-retreived
    ;;         pupil-offset-y      =y-offset-retreived
    ;;         correct-x           =x-object-retreived
    ;;         correct-y           =y-object-retreived
    ;; ==>
    ;;     !bind!                  =x-min-new(update-search-min =x-offset-current =x-offset-retreived =x-object-retreived =x-min)
    ;;     !bind!                  =x-max-new(update-search-max =x-offset-current =x-offset-retreived =x-object-retreived =x-max)
    ;;     !bind!                  =y-min-new(update-search-min =y-offset-current =y-offset-retreived =y-object-retreived =y-min)
    ;;     !bind!                  =y-max-new(update-search-max =y-offset-current =y-offset-retreived =y-object-retreived =y-max)
    ;;     !output!                (Retrieved something and update search area    x-min =x-min =x-min-new x-max =x-max =x-max-new y-min =y-min =y-min-new y-max =y-max =y-max-new)
    ;;     =imaginal>            
    ;;         search-x-min        =x-min-new
    ;;         search-x-max        =x-max-new
    ;;         search-y-min        =y-min-new
    ;;         search-y-max        =y-max-new
    ;;     -visual>
    ;;     -visual-location>
    ;;     -retrieval>
    ;;     =goal>            
    ;;         intention           nil
    ;; )  
    ;;(spp retrieve-pupil-successful-something :u 2) ;; lower utility than for correct position but still higher than find next object because knowledge is then used
    


    ;; ;; clear retrieval buffer after failed try to retreive
    ;; (p retrieve-pupil-fail
    ;;     =goal>
    ;;         isa                 goal
    ;;         state               estimate-gaze
    ;;         intention           retrieval
    ;;     ?retrieval>
    ;;         buffer              failure
    ;; ==>
    ;;     !output!                (Retrieval NOT successful!)
    ;;     ;;-retrieval>
    ;;     =goal>            
    ;;         intention           nil
    ;;     =retrieval>
    ;; ) 


    ;;*************************************************************************
    ;;
    ;; Identify Objects
    ;;
    ;;*************************************************************************


    ;; search for an object within that range
    (p find-an-object
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           nil
            decision            nil ;; final decision (after successful retrieval) has not been made yet
        ?visual-location>
            state               free
            buffer              empty
        ?manual>
            state free
        ?visual>
            state free
        ;;?retrieval>
        ;;    state               free
        ;;    buffer              empty
        =imaginal>
            isa                 belief
            search-x-min        =search-x-min
            search-x-max        =search-x-max
            search-y-min        =search-y-min
            search-y-max        =search-y-max
            ;;possible-x          =x ;; only if an object has already been attended
            ;;possible-y          =y ;; only if an object has already been attended
            ;;possible-item       =value ;; only if an object has already been attended
    ==>
        +visual-location>
            kind                image
            >= screen-x         =search-x-min
            <= screen-x         =search-x-max
            >= screen-y         =search-y-min
            <= screen-y         =search-y-max
            - value             "eye" ;; not the eye (pupil is kind oval, excluded already via kind image)
            ;;- screen-x          =x
            ;;- screen-y          =y
        =imaginal>
        -visual>
        =goal>
            intention           search
    )

    ;; alternatively look again into the eyes
    (p focus-pupil
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           nil
            decision            nil ;; final decision (after successful retrieval) has not been made yet
        ?visual-location>
            state               free
            buffer              empty
        ?manual>
            state free
        ?visual>
            state free
        =imaginal>
            isa                 belief
            search-x-min        =search-x-min
            search-y-min        =search-y-min
            pupil-x             =pupil-x
            pupil-y             =pupil-y
        =visual>
            - color             black ;; not after looking into the pupil
    ==>
        +visual-location>
            kind                oval
            screen-x            =pupil-x
            screen-y            =pupil-y
        =imaginal>
        =visual>
        =goal>
            intention           search
    )

    ;; report object
    (p report-object
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           nil
        ?visual-location>
            state               free
            buffer              empty
        ?manual>
            state free
        ?visual>
            state free
        ?vocal> state free
        =imaginal>
            isa                 belief
            possible-item       =value ;; only if an object has already been attended
        =visual>
            - color             black ;; not after looking into the pupil
    ==>
        !eval!                  (windows-speak-subject (format nil "~a" =value)) ;; speach output
        +vocal>
            cmd                 speak
            string              =value
        =imaginal>
        =goal>
            state               get-feedback
        !output!                (=value)
    )


    ;; move eyes
    (p move-eyes-to-pupil
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           search
        ?visual-location>
            state               free
        =visual-location>
            kind                oval
            color               black
            screen-x            =x
            screen-y            =y
            value               =value
        ?visual>
            state               free
        ==>
        +visual>
            cmd                 move-attention
            screen-pos           =visual-location
        -retrieval>
        =goal>
            intention          nil
    )

    ;; move eyes
    (p move-eyes-to-object
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           search
        ?visual-location>
            state               free
        =visual-location>
            kind                image
            screen-x            =x
            screen-y            =y
            value               =value
        =imaginal>
        ?visual>
            state               free
            buffer              empty
        ;;=visual>
        ;;    - screen-pos        =visual-location
        ==>
        +visual>
            cmd                 move-attention
            screen-pos           =visual-location
        =imaginal>
            possible-x          =x
            possible-y          =y
        =visual-location>
        -retrieval>
        ;;=goal>
        ;;    intention           check-object
    )


    ;; check if information about this object is available
    ;;(p check-current-object
    ;;    =goal>
    ;;        isa                 goal
    ;;        state               estimate-gaze
    ;;        intention           check-object
    ;;    =visual-location>
    ;;        kind                oval
    ;;        - color             black
    ;;        screen-x            =x
    ;;        screen-y            =y
    ;;    =imaginal>
    ;;    ?visual>
    ;;        state               free
    ;;    ?retrieval>
    ;;        state               free
    ;;==>
    ;;    +retrieval>
    ;;        ISA                 belief
    ;;        possible-x          =x-offset
    ;;        possible-y          =y-offset
    ;;    =imaginal>
    ;;        possible-x          =x
    ;;        possible-y          =y
    ;;    =visual-location>
    ;;    -retrieval>
    ;;)


    ;; save name of current object for reporting item
    (p save-current-object
        =goal>
            isa                 goal
            state               estimate-gaze
            intention           search
        =visual>
            value               =value
        =visual-location>
            kind                image
            screen-x            =x
            screen-y            =y
        =imaginal>
            possible-x          =x
            possible-y          =y
        ?visual>
            state               free
    ==>
        !bind!                  =clean-value (clean-words =value)

        =imaginal>
            possible-item       =clean-value
        =visual>        
        =goal>
            intention          nil
    )


    ;; feedback
    (p get-feedback-correct
        =goal>
            isa                 goal
            state               get-feedback
          - feedback-mode       none
            target-item         =target
            target-x            =target-x
            target-y            =target-y
        ?vocal>
            state               free
        =imaginal>
            isa                 belief
            possible-item       =target
            correct             nil
    ==>
        !output!                (yes)
        !eval!                  (windows-speak-confederate "yes") ;; speach output
        +vocal>
            cmd                 speak
            string              "yes"
        =imaginal>
            correct             "yes"
            correct-item        =target
            correct-x           =target-x
            correct-y           =target-y
        =goal>
            state               report-decision
    )

    ;; feedback
    (p get-feedback-incorrect
        =goal>
            isa                 goal
            state               get-feedback
          - feedback-mode       none
          - feedback-mode       yes_no
            target-item         =target
            target-x            =target-x
            target-y            =target-y
        ?vocal>
            state               free
        =imaginal>
            isa                 belief
          - possible-item       =target
            correct             nil
    ==>
        !bind!                  =feedback (format nil "no, ~a" =target)
        !output!                (=feedback)
        !eval!                  (windows-speak-confederate =feedback) ;; speach output
        +vocal>
            cmd                 speak
            string              =feedback
        =imaginal>
            correct             "no"
            correct-item        =target
            correct-x           =target-x
            correct-y           =target-y
        =goal>
            state               show-target
    )

    ;; feedback
    (p get-feedback-incorrect-no-object
        =goal>
            isa                 goal
            state               get-feedback
            feedback-mode       yes_no
            target-item         =target
        ?vocal>
            state               free
        =imaginal>
            isa                 belief
          - possible-item       =target
            correct             nil
    ==>
        !output!                (no)
        !eval!                  (windows-speak-confederate "no") ;; speach output
        +vocal>
            cmd                 speak
            string              "no"
        =imaginal>
            correct             "no"
        =goal>
            state               report-decision
    )

    ;; no feedback
    (p get-feedback-none
        =goal>
            isa                 goal
            state               get-feedback
            feedback-mode       none
    ==>
        =goal>
            state               report-decision
    )

    
    (p find-target-after-feedback
        =goal>
            isa                 goal
            state               show-target
            target-x            =target-x
            target-y            =target-y
        ?visual-location>
            state               free
    ==>
        +visual-location>
            kind                image
            screen-x            =target-x
            screen-y            =target-y
        =goal>
            state               show-target-find
    )

    (p attend-target-after-feedback
        =goal>
            isa                 goal
            state               show-target-find
        =visual-location>
            kind                image
        ?visual>
            state               free
    ==>
        +visual>
            cmd                 move-attention
            screen-pos          =visual-location
        =goal>
            state               show-target-attend
    )

    
    (p target-attended-after-feedback
        =goal>
            isa                 goal
            state               show-target-attend
        =visual>
    ==>
        =goal>
            state               report-decision
    )

    (p target-not-found-after-feedback
        =goal>
            isa                 goal
            state               show-target-find
        ?visual-location>
            buffer              failure
    ==>
        =goal>
            state               report-decision
    )

    (p target-attend-failed-after-feedback
        =goal>
            isa                 goal
            state               show-target-attend
        ?visual>
            state               error
    ==>
        =goal>
            state               report-decision
    )

    ;; save object and start new trial
    (p clean-final-object
        =goal>
            isa                 goal
            state               report-decision
        ?vocal>
            state free
        =imaginal>
            - search-x-min      nil
    ==>
        =imaginal>
            search-x-min        nil
            search-x-max        nil
            search-y-min        nil
            search-y-max        nil
            possible-item       nil
            correct-item        nil
        
    )

    ;; save object and start new trial
    (p save-final-object
        =goal>
            isa                 goal
            state               report-decision
        ?vocal>
            state free
        =imaginal>
            search-x-min        nil
            search-x-max        nil
            search-y-min        nil
            search-y-max        nil
            possible-item       nil
            correct-item        nil
    ==>
        =goal>
            isa                 goal
            state               estimate-gaze
            decision            nil
        -visual-location>
        -retrieval>
    )

    

    ;;(sgp :v nil)
            
            
)
