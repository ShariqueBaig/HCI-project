/* =================================================================
   Academic Performance Assessment - study logic
   Plain JavaScript, no libraries, no build step.

   The page runs a fixed sequence of phases. Each phase has a duration
   in seconds (phase 0 is controlled by the participant). Keyboard and
   mouse events are recorded with the phase they happened in, so the
   separate telemetry application can correlate behaviour with load.
   ================================================================= */

/* -----------------------------------------------------------------
   1. Study structure
------------------------------------------------------------------ */

// Phase 0 is the consent screen, so its duration is not fixed.
var phases = [
  { id: "consent", number: 0, name: "Participant Consent", duration: null },
  { id: "baseline", number: 1, name: "Baseline Typing", duration: 180 },
  { id: "reading", number: 2, name: "Reading Comprehension", duration: 240 },
  { id: "timed", number: 3, name: "Timed Assessment", duration: 240 },
  { id: "pressure", number: 4, name: "Performance Pressure", duration: 180 },
  // Phase 5 is the frustration induction, labelled neutrally in the interface.
  { id: "frustration", number: 5, name: "Session Verification", duration: 240 },
  { id: "recovery", number: 6, name: "Recovery and Feedback", duration: 120 }
];

var TOTAL_SECONDS = 1200; // 3 + 4 + 4 + 3 + 4 + 2 minutes

/* -----------------------------------------------------------------
   2. State
------------------------------------------------------------------ */

var telemetry = {
  participantId: generateParticipantId(),
  sessionStart: null,
  sessionEnd: null,
  events: [],
  mouseClicks: 0,
  mouseMoves: 0,
  keyPresses: 0,
  backspaces: 0,
  phaseTransitions: []
};

var responses = {
  baselineCopy: "",
  reading: { q1: null, q2: null, q3: null, short1: "", short2: "" },
  timed: [],
  pressure: [],
  verificationCodes: []
};

var survey = {
  stress: 5,
  difficulty: 5,
  focus: 5,
  feedback: ""
};

var currentPhase = phases[0];
var phaseStartedAt = null;
var phaseEndsAt = null;
var phaseTicker = null;
var interruptionTimer = null;

var recording = false;      // true only after consent
var studyFinished = false;
var finalResults = null;

var MAX_EVENTS = 60000;     // safety limit, roughly 19k mouse moves in 20 minutes
var lastMouseMoveAt = 0;

/* -----------------------------------------------------------------
   3. Small helpers
------------------------------------------------------------------ */

function byId(id) {
  return document.getElementById(id);
}

function generateParticipantId() {
  // Letters that are easy to confuse (I, O, 0, 1) are left out.
  var characters = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
  var id = "P-";
  for (var i = 0; i < 8; i++) {
    id += characters.charAt(Math.floor(Math.random() * characters.length));
  }
  return id;
}

// Codes are stored without spaces and always in capitals so that two
// spellings of the same code end up in the same file name.
function normaliseParticipantId(value) {
  return String(value).replace(/\s+/g, "").toUpperCase();
}

function participantIdIsValid(id) {
  return /^[A-Z0-9][A-Z0-9._-]{2,19}$/.test(id);
}

function updateParticipantChip() {
  byId("participant-chip").textContent = "Participant " + telemetry.participantId;
}

function formatTime(totalSeconds) {
  var minutes = Math.floor(totalSeconds / 60);
  var seconds = totalSeconds % 60;
  return minutes + ":" + (seconds < 10 ? "0" + seconds : seconds);
}

function currentPhaseIndex() {
  return phases.indexOf(currentPhase);
}

/* -----------------------------------------------------------------
   4. Telemetry
------------------------------------------------------------------ */

function recordEvent(type, extra) {
  if (!recording || studyFinished) {
    return;
  }
  if (telemetry.events.length >= MAX_EVENTS) {
    return;
  }

  var event = {
    timestamp: Date.now(),
    type: type,
    phase: currentPhase.id
  };

  if (extra) {
    for (var key in extra) {
      if (Object.prototype.hasOwnProperty.call(extra, key)) {
        event[key] = extra[key];
      }
    }
  }

  telemetry.events.push(event);

  // Counters are kept in step with the recorded events.
  if (type === "mousemove") {
    telemetry.mouseMoves++;
  } else if (type === "click") {
    telemetry.mouseClicks++;
  } else if (type === "keydown") {
    telemetry.keyPresses++;
    if (extra && extra.key === "Backspace") {
      telemetry.backspaces++;
    }
  }
}

function pointData(event) {
  return {
    x: Math.round(event.clientX),
    y: Math.round(event.clientY)
  };
}

function setupTelemetryListeners() {
  window.addEventListener("mousemove", function (event) {
    if (!recording || studyFinished) {
      return;
    }
    var now = Date.now();
    // Mouse moves are throttled to about 16 per second to keep the file
    // a sensible size; the movement itself is still continuous.
    if (now - lastMouseMoveAt < 60) {
      return;
    }
    lastMouseMoveAt = now;
    recordEvent("mousemove", pointData(event));
  });

  document.addEventListener("mousedown", function (event) {
    recordEvent("mousedown", pointData(event));
  });

  document.addEventListener("mouseup", function (event) {
    recordEvent("mouseup", pointData(event));
  });

  document.addEventListener("click", function (event) {
    recordEvent("click", pointData(event));
  });

  document.addEventListener("dblclick", function (event) {
    recordEvent("dblclick", pointData(event));
  });

  document.addEventListener("keydown", function (event) {
    recordEvent("keydown", { key: event.key });
  });

  document.addEventListener("keyup", function (event) {
    recordEvent("keyup", { key: event.key });
  });

  window.addEventListener("focus", function () {
    recordEvent("focus");
  });

  window.addEventListener("blur", function () {
    recordEvent("blur");
  });
}

/* -----------------------------------------------------------------
   5. Phase engine
------------------------------------------------------------------ */

function recordPhaseStart(phase) {
  var timestamp = Date.now();
  telemetry.events.push({
    timestamp: timestamp,
    type: "phase_start",
    phase: phase.id
  });
  telemetry.phaseTransitions.push({
    phase: phase.id,
    phaseNumber: phase.number,
    phaseName: phase.name,
    timestamp: timestamp
  });
}

function showPhaseSection(id) {
  var sections = document.querySelectorAll(".phase");
  for (var i = 0; i < sections.length; i++) {
    sections[i].hidden = sections[i].getAttribute("data-phase") !== id;
  }
  window.scrollTo(0, 0);
}

function goToPhase(index) {
  if (studyFinished) {
    return;
  }

  clearInterval(phaseTicker);
  clearTimeout(interruptionTimer);
  byId("modal-overlay").hidden = true;

  if (index >= phases.length) {
    finishStudy();
    return;
  }

  var phase = phases[index];
  currentPhase = phase;
  phaseStartedAt = Date.now();
  phaseEndsAt = phase.duration === null ? null : phaseStartedAt + phase.duration * 1000;

  document.body.setAttribute("data-phase", phase.id);
  showPhaseSection(phase.id);
  recordPhaseStart(phase);
  updateHeader();

  if (phase.duration !== null) {
    phaseTicker = setInterval(tickPhase, 250);
  }

  if (phase.id === "timed") {
    startTimedAssessment();
  } else if (phase.id === "pressure") {
    startPressureAssessment();
  } else if (phase.id === "frustration") {
    startVerificationPhase();
  }
}

function tickPhase() {
  if (!phaseEndsAt) {
    return;
  }
  updateHeader();

  if (Date.now() >= phaseEndsAt) {
    clearInterval(phaseTicker);
    goToPhase(currentPhaseIndex() + 1);
  }
}

function updateHeader() {
  var percent = overallPercent();

  byId("phase-label").textContent = currentPhase.name;
  byId("phase-count").textContent =
    currentPhase.number === 0 ? "Pre-study" : "Phase " + currentPhase.number + " of 6";

  if (phaseEndsAt) {
    var remaining = Math.max(0, Math.ceil((phaseEndsAt - Date.now()) / 1000));
    byId("time-label").textContent = "Time remaining " + formatTime(remaining);
  } else {
    byId("time-label").textContent = "Time remaining \u2014";
  }

  byId("progress-fill").style.width = percent + "%";
  byId("percent-label").textContent = percent + "% complete";

  // The participant can leave any of the middle sections early; the consent
  // screen and the final feedback section have their own buttons.
  byId("next-section-button").hidden = currentPhase.number < 1 || currentPhase.number >= 6;
}

function setupNextSectionButton() {
  byId("next-section-button").addEventListener("click", function () {
    if (studyFinished || currentPhase.number < 1 || currentPhase.number >= 6) {
      return;
    }
    goToPhase(currentPhaseIndex() + 1);
  });
}

function overallPercent() {
  var done = 0;

  for (var i = 1; i < phases.length; i++) {
    if (phases[i].number < currentPhase.number) {
      done += phases[i].duration;
    }
  }

  if (currentPhase.duration && phaseStartedAt) {
    var elapsed = (Date.now() - phaseStartedAt) / 1000;
    done += Math.min(currentPhase.duration, elapsed);
  }

  var percent = Math.round((done / TOTAL_SECONDS) * 100);
  return Math.max(0, Math.min(100, percent));
}

/* -----------------------------------------------------------------
   6. Phase 0 - consent
------------------------------------------------------------------ */

function setupConsent() {
  var input = byId("participant-input");
  var checkbox = byId("consent-checkbox");
  var startButton = byId("start-button");
  var status = byId("consent-status");

  // A code is generated so the field is never empty, but the participant
  // can replace it with the code the researcher handed to them.
  input.value = telemetry.participantId;
  updateParticipantChip();

  function setStatus(text, kind) {
    status.textContent = text;
    status.className = kind ? "status-line " + kind : "status-line";
  }

  function refreshStartButton() {
    var id = normaliseParticipantId(input.value);
    telemetry.participantId = id;
    updateParticipantChip();

    var idIsValid = participantIdIsValid(id);
    startButton.disabled = !idIsValid || !checkbox.checked;

    if (!idIsValid) {
      setStatus("Enter a participant code of at least 3 letters or numbers before starting.", "status-warn");
    } else if (checkbox.checked) {
      setStatus("Consent recorded. You can begin when you are ready.", "status-ok");
    } else {
      setStatus("Consent is required before the assessment can start.");
    }
  }

  input.addEventListener("input", refreshStartButton);
  input.addEventListener("blur", function () {
    input.value = normaliseParticipantId(input.value);
    refreshStartButton();
  });

  checkbox.addEventListener("change", refreshStartButton);

  startButton.addEventListener("click", function () {
    if (recording) {
      return;
    }
    var id = normaliseParticipantId(input.value);
    if (!participantIdIsValid(id)) {
      refreshStartButton();
      input.focus();
      return;
    }
    telemetry.participantId = id;
    recording = true;
    telemetry.sessionStart = Date.now();
    goToPhase(1);
  });

  refreshStartButton();
}

/* -----------------------------------------------------------------
   7. Phase 1 - baseline typing
------------------------------------------------------------------ */

function setupBaselinePhase() {
  byId("copy-input").addEventListener("input", function () {
    responses.baselineCopy = this.value;
  });
}

/* -----------------------------------------------------------------
   8. Phase 2 - reading comprehension
------------------------------------------------------------------ */

function setupReadingPhase() {
  byId("reading-submit").addEventListener("click", function () {
    var form = byId("reading-form");
    var q1 = form.querySelector('input[name="q1"]:checked');
    var q2 = form.querySelector('input[name="q2"]:checked');
    var q3 = form.querySelector('input[name="q3"]:checked');
    var short1 = byId("reading-short-1").value.trim();
    var short2 = byId("reading-short-2").value.trim();
    var status = byId("reading-status");

    if (!q1 || !q2 || !q3 || short1 === "" || short2 === "") {
      status.textContent = "Please answer all five questions before submitting.";
      status.className = "status-line status-warn";
      return;
    }

    responses.reading = {
      q1: q1.value,
      q2: q2.value,
      q3: q3.value,
      short1: short1,
      short2: short2
    };

    var fields = form.querySelectorAll("input, textarea");
    for (var i = 0; i < fields.length; i++) {
      fields[i].disabled = true;
    }
    this.disabled = true;

    status.textContent = "Responses saved. When you are ready, use \u201cNext section\u201d at the top of the page to continue.";
    status.className = "status-line status-ok";
  });
}

/* -----------------------------------------------------------------
   9. Question rendering (used by phases 3 and 4)
------------------------------------------------------------------ */

function renderChoiceQuestion(box, question, counter, onChoice) {
  var optionsHtml = "";
  for (var i = 0; i < question.options.length; i++) {
    optionsHtml +=
      '<button type="button" class="option" data-index="' + i + '">' +
        '<span class="option-key">' + String.fromCharCode(65 + i) + "</span>" +
        '<span class="option-text">' + question.options[i] + "</span>" +
      "</button>";
  }

  box.innerHTML =
    '<p class="question-counter">' + counter + "</p>" +
    '<h3 class="question-text">' + question.prompt + "</h3>" +
    '<div class="options">' + optionsHtml + "</div>" +
    '<p class="question-note">Choose one answer to continue.</p>';

  var buttons = box.querySelectorAll(".option");
  for (var j = 0; j < buttons.length; j++) {
    buttons[j].addEventListener("click", function () {
      var selected = this;
      for (var k = 0; k < buttons.length; k++) {
        buttons[k].disabled = true;
      }
      selected.classList.add("option-selected");
      onChoice(Number(selected.getAttribute("data-index")));
    });
  }
}

function showMemoryQuestion(box, question, counter, onChoice, phaseId) {
  box.innerHTML =
    '<p class="question-counter">' + counter + "</p>" +
    '<h3 class="question-text">Memorise the code below.</h3>' +
    '<p class="memory-code">' + question.memory + "</p>" +
    '<p class="question-note" id="memory-countdown">The code will be hidden in 6 seconds.</p>';

  var secondsLeft = 6;
  var countdown = setInterval(function () {
    secondsLeft--;
    var note = byId("memory-countdown");

    if (!note || currentPhase.id !== phaseId) {
      clearInterval(countdown);
      return;
    }

    if (secondsLeft > 0) {
      note.textContent = "The code will be hidden in " + secondsLeft + " seconds.";
      return;
    }

    clearInterval(countdown);
    renderChoiceQuestion(box, question, counter, onChoice);
  }, 1000);
}

function recordAnswer(list, question, choice) {
  list.push({
    question: question.prompt,
    answer: question.options[choice],
    correct: choice === question.correct
  });
}

/* -----------------------------------------------------------------
   10. Phase 3 - timed assessment
------------------------------------------------------------------ */

var timedQuestions = [
  {
    prompt: "91 + 47 \u2212 26 = ?",
    options: ["108", "112", "122", "102"],
    correct: 1
  },
  {
    prompt: "Which of the following codes did you just see?",
    options: ["K7M4P9", "K7N4P9", "K7M4R9", "K7M9P4"],
    correct: 0,
    memory: "K7M4P9"
  },
  {
    prompt: "All engineers are problem solvers. Some problem solvers are artists. Which statement must be true?",
    options: [
      "All artists are engineers.",
      "Some engineers are problem solvers.",
      "Some artists are engineers.",
      "No engineers are artists."
    ],
    correct: 1
  },
  {
    prompt: "15 \u00d7 6 \u2212 12 = ?",
    options: ["72", "78", "88", "68"],
    correct: 1
  },
  {
    prompt: "If A is taller than B, and B is taller than C, who is the shortest?",
    options: ["A", "B", "C", "Cannot be determined"],
    correct: 2
  },
  {
    prompt: "A meeting starts at 10:45 and lasts 50 minutes. When does it end?",
    options: ["11:25", "11:35", "11:30", "11:45"],
    correct: 1
  }
];

var timedIndex = 0;
var timedAnsweredCount = 0;

function startTimedAssessment() {
  timedIndex = 0;
  timedAnsweredCount = 0;
  byId("timed-answered").textContent = "0 answered";
  renderTimedQuestion();
}

function renderTimedQuestion() {
  var box = byId("timed-question");

  if (timedIndex >= timedQuestions.length) {
    box.innerHTML =
      '<p class="question-done">You have answered every question in this section. ' +
      "The next section starts automatically when the timer ends.</p>";
    return;
  }

  var question = timedQuestions[timedIndex];
  var counter = "Question " + (timedIndex + 1) + " of " + timedQuestions.length;

  var onChoice = function (choice) {
    recordAnswer(responses.timed, question, choice);
    timedAnsweredCount++;
    byId("timed-answered").textContent = timedAnsweredCount + " answered";
    timedIndex++;
    setTimeout(renderTimedQuestion, 450);
  };

  if (question.memory) {
    showMemoryQuestion(box, question, counter, onChoice, "timed");
  } else {
    renderChoiceQuestion(box, question, counter, onChoice);
  }
}

/* -----------------------------------------------------------------
   11. Phase 4 - performance pressure
------------------------------------------------------------------ */

var pressureQuestions = [
  {
    prompt: "84 \u00f7 7 + 19 = ?",
    options: ["31", "29", "35", "27"],
    correct: 0
  },
  {
    prompt: "A report is 240 pages long. You have read 35% of it. How many pages have you read?",
    options: ["72", "84", "96", "70"],
    correct: 1
  },
  {
    prompt: "Which code were you asked to memorise in the previous section?",
    options: ["K7M4P9", "K7M9P4", "R7M2KQ4", "M3QX8T2"],
    correct: 0
  },
  {
    prompt: "17 + 28 + 45 \u2212 30 = ?",
    options: ["60", "58", "70", "55"],
    correct: 0
  },
  {
    prompt: "No student who missed the deadline received credit. Bilal received credit. Which conclusion must be true?",
    options: [
      "Bilal missed the deadline.",
      "Bilal did not miss the deadline.",
      "Every student received credit.",
      "Bilal is the only student who received credit."
    ],
    correct: 1
  },
  {
    prompt: "Which number completes the series? 3, 6, 12, 24, ___",
    options: ["36", "42", "48", "30"],
    correct: 2
  }
];

var pressureIndex = 0;

function startPressureAssessment() {
  pressureIndex = 0;
  renderPressureQuestion();
}

function renderPressureQuestion() {
  var box = byId("pressure-question");
  var counter = "Question " + (14 + pressureIndex) + " of 30";
  byId("pressure-counter").textContent = counter;

  if (pressureIndex >= pressureQuestions.length) {
    box.innerHTML =
      '<p class="question-done">You have reached the end of the available questions in this section. ' +
      "The next section starts automatically when the timer ends.</p>";
    return;
  }

  var question = pressureQuestions[pressureIndex];

  renderChoiceQuestion(box, question, counter, function (choice) {
    recordAnswer(responses.pressure, question, choice);
    pressureIndex++;
    setTimeout(renderPressureQuestion, 400);
  });
}

/* -----------------------------------------------------------------
   12. Phase 5 - verification (frustration induction)
------------------------------------------------------------------ */

var verificationCodes = [
  { code: "R7M2KQ4", forceFirstFailure: false },
  { code: "M3QX8T2", forceFirstFailure: true }
];

var verificationIndex = 0;

function startVerificationPhase() {
  verificationIndex = 0;
  renderVerificationTask();
  scheduleInterruption();
}

function renderVerificationTask() {
  var box = byId("frustration-task");

  if (verificationIndex >= verificationCodes.length) {
    box.innerHTML =
      '<h3 class="question-text">Verification complete</h3>' +
      '<p class="question-note">Thank you. Your responses have been recorded for filing. ' +
      "Please wait; this section ends automatically.</p>";
    return;
  }

  var item = verificationCodes[verificationIndex];

  box.innerHTML =
    '<p class="question-counter">Verification step ' + (verificationIndex + 1) +
      " of " + verificationCodes.length + "</p>" +
    '<h3 class="question-text">Please retype the code shown below.</h3>' +
    '<p class="code-display">' + item.code + "</p>" +
    '<input type="text" id="code-input" class="code-input" autocomplete="off" ' +
      'autocapitalize="characters" spellcheck="false" placeholder="Type the code here">' +
    '<div class="task-actions">' +
      '<button type="button" class="btn btn-primary" id="code-continue">Continue</button>' +
    "</div>" +
    '<p class="validation-message" role="alert"></p>';

  var input = byId("code-input");
  var button = byId("code-continue");
  var message = box.querySelector(".validation-message");
  var firstAttempt = true;

  function setMessage(text) {
    message.textContent = text;
  }

  function submitCode() {
    var value = input.value.trim().toUpperCase();

    if (value === "") {
      setMessage("Please enter the code before continuing.");
      input.focus();
      return;
    }

    delayedAction(button, function () {
      if (item.forceFirstFailure && firstAttempt) {
        // The first attempt is rejected even when the code is correct.
        firstAttempt = false;
        setMessage("Validation failed. Please re-enter your response.");
        input.value = "";
        input.focus();
        return;
      }

      if (value !== item.code) {
        setMessage("Validation failed. Please re-enter your response.");
        input.value = "";
        input.focus();
        return;
      }

      responses.verificationCodes.push({ code: item.code, matched: true });
      verificationIndex++;
      renderVerificationTask();
    });
  }

  button.addEventListener("click", submitCode);
  input.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {
      event.preventDefault();
      if (!button.disabled) {
        submitCode();
      }
    }
  });
  input.focus();
}

// Buttons in this section wait 800-1200 ms before responding.
function delayedAction(button, action) {
  var originalText = button.textContent;
  button.disabled = true;
  button.textContent = "Processing...";

  var delay = 800 + Math.random() * 400;

  setTimeout(function () {
    button.disabled = false;
    button.textContent = originalText;
    action();
  }, delay);
}

function scheduleInterruption() {
  clearTimeout(interruptionTimer);
  var delay = 12000 + Math.random() * 16000;

  interruptionTimer = setTimeout(function () {
    if (studyFinished || currentPhase.id !== "frustration") {
      return;
    }
    openInterruptionModal();
    recordEvent("interruption_shown");
    scheduleInterruption();
  }, delay);
}

function openInterruptionModal() {
  var overlay = byId("modal-overlay");
  if (!overlay.hidden) {
    return;
  }
  overlay.hidden = false;
  byId("modal-button").focus();
}

function setupModal() {
  byId("modal-button").addEventListener("click", function () {
    byId("modal-overlay").hidden = true;
    recordEvent("interruption_dismissed");
  });
}

/* -----------------------------------------------------------------
   13. Phase 6 - recovery and survey
------------------------------------------------------------------ */

function setupSurvey() {
  var keys = ["stress", "difficulty", "focus"];

  for (var i = 0; i < keys.length; i++) {
    (function (key) {
      var input = byId("survey-" + key);
      var output = byId(key + "-value");
      input.addEventListener("input", function () {
        output.textContent = input.value;
      });
    })(keys[i]);
  }

  byId("survey-submit").addEventListener("click", function () {
    collectSurvey();
    byId("survey-status").textContent = "Responses recorded. Finishing the session...";
    byId("survey-status").className = "status-line status-ok";
    finishStudy();
  });
}

function collectSurvey() {
  survey.stress = Number(byId("survey-stress").value);
  survey.difficulty = Number(byId("survey-difficulty").value);
  survey.focus = Number(byId("survey-focus").value);
  survey.feedback = byId("survey-feedback").value.trim();
}

/* -----------------------------------------------------------------
   14. Finishing the study and exporting the JSON file
------------------------------------------------------------------ */

function finishStudy() {
  if (studyFinished) {
    return;
  }
  studyFinished = true;

  clearInterval(phaseTicker);
  clearTimeout(interruptionTimer);
  byId("modal-overlay").hidden = true;

  if (telemetry.sessionStart === null) {
    telemetry.sessionStart = Date.now();
  }
  telemetry.sessionEnd = Date.now();

  collectSurvey();

  var durationSeconds = Math.round((telemetry.sessionEnd - telemetry.sessionStart) / 1000);

  finalResults = {
    participantId: telemetry.participantId,
    events: telemetry.events,
    telemetry: telemetry,
    responses: responses,
    survey: survey,
    timestamps: {
      sessionStart: telemetry.sessionStart,
      sessionEnd: telemetry.sessionEnd,
      durationSeconds: durationSeconds,
      phaseTransitions: telemetry.phaseTransitions
    }
  };

  document.body.setAttribute("data-phase", "complete");
  showPhaseSection("complete");

  byId("phase-label").textContent = "Study complete";
  byId("phase-count").textContent = "Session ended";
  byId("time-label").textContent = "Time remaining 0:00";
  byId("next-section-button").hidden = true;
  byId("progress-fill").style.width = "100%";
  byId("percent-label").textContent = "100% complete";

  byId("summary-id").textContent = telemetry.participantId;
  byId("summary-events").textContent = telemetry.events.length + " recorded events";
  byId("summary-duration").textContent =
    (Math.round((durationSeconds / 60) * 10) / 10) + " minutes recorded";

  downloadResults(finalResults);
}

function downloadResults(results) {
  var json = JSON.stringify(results, null, 2);
  var blob = new Blob([json], { type: "application/json" });
  var url = URL.createObjectURL(blob);

  var link = document.createElement("a");
  link.href = url;
  link.download = "study-results-" + results.participantId + ".json";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);

  setTimeout(function () {
    URL.revokeObjectURL(url);
  }, 5000);
}

function setupCompletionScreen() {
  byId("retry-download").addEventListener("click", function () {
    if (finalResults) {
      downloadResults(finalResults);
    }
  });
}

/* -----------------------------------------------------------------
   15. Start up
------------------------------------------------------------------ */

function init() {
  setupConsent();
  setupBaselinePhase();
  setupReadingPhase();
  setupSurvey();
  setupModal();
  setupNextSectionButton();
  setupCompletionScreen();
  setupTelemetryListeners();
  updateHeader();
}

init();
