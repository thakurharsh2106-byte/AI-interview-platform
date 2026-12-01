const state = {
  user: null,
  activeView: "auth",
  interviews: [],
  qbanks: [],
  currentInterview: null,
  currentQuestions: [],
  activeQIndex: 0,
  webcamStream: null,
  recognition: null,
  isRecording: false,
  quizData: null,
  quizIndex: 0,
};

function el(id) {
  return document.getElementById(id);
}

function showToast(message, type = "info") {
  const region = el("toast-region");
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  node.textContent = message;
  region.appendChild(node);
  setTimeout(() => node.remove(), 4000);
}

function setAuthError(msg) {
  const box = el("auth-error-box");
  if (!msg) {
    box.classList.add("hidden");
    box.textContent = "";
    return;
  }
  box.textContent = msg;
  box.classList.remove("hidden");
}

function updateAuthUI(user) {
  state.user = user || null;
  const loggedIn = Boolean(state.user);

  el("app-nav-links").classList.toggle("hidden", !loggedIn);
  el("user-badge").classList.toggle("hidden", !loggedIn);
  el("open-settings-btn").classList.toggle("hidden", !loggedIn);
  el("logout-btn").classList.toggle("hidden", !loggedIn);
  el("header-login-btn").classList.toggle("hidden", loggedIn);

  if (loggedIn) {
    el("user-badge").textContent = state.user.name;
  }
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    updateAuthUI(null);
    switchView("auth");
    throw new Error("Please log in to continue.");
  }
  if (!res.ok) {
    throw new Error(data.detail || data.error || "Request failed");
  }
  return data;
}

function switchView(viewName) {
  if (!state.user && viewName !== "auth") {
    viewName = "auth";
  }
  state.activeView = viewName;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  const target = el(`view-${viewName}`);
  if (target) target.classList.add("active");

  document.querySelectorAll(".nav-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === viewName);
  });

  if (!state.user) return;

  if (viewName === "questions") {
    loadQuestionBanks();
  } else if (viewName === "quiz") {
    loadQuiz();
  } else if (viewName === "dashboard") {
    loadDashboard();
  }
}

function setAuthTab(mode) {
  const isLogin = mode === "login";
  el("tab-login").classList.toggle("active", isLogin);
  el("tab-signup").classList.toggle("active", !isLogin);
  el("tab-login").setAttribute("aria-selected", String(isLogin));
  el("tab-signup").setAttribute("aria-selected", String(!isLogin));
  el("login-form").classList.toggle("hidden", !isLogin);
  el("signup-form").classList.toggle("hidden", isLogin);
  setAuthError("");
}

async function loadHealth() {
  const data = await apiFetch("/api/health");
  updateAuthUI(data.user);

  const badge = el("ai-mode-badge");
  if (data.aiMode === "live") {
    badge.className = "pill pill-success";
    badge.textContent = `Gemini Live (${data.model})`;
  } else {
    badge.className = "pill pill-warning";
    badge.textContent = "Offline Demo Mode";
  }

  if (data.authenticated) {
    el("stat-interviews").textContent = data.stats.interviews;
    el("stat-qbanks").textContent = data.stats.questionBanks;
    el("stat-points").textContent = data.stats.points;
    el("stat-hearts").textContent = data.stats.hearts;
  }
  return data;
}

async function loadDashboard() {
  const health = await loadHealth();
  if (!health.authenticated) {
    switchView("auth");
    return;
  }

  state.interviews = await apiFetch("/api/interviews");
  const container = el("interview-list");
  container.innerHTML = "";

  if (state.interviews.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No mock interviews yet. Click '+ Add New Interview' to create your first one.";
    container.appendChild(empty);
    return;
  }

  for (const item of state.interviews) {
    const card = document.createElement("div");
    card.className = "item-card";

    const title = document.createElement("h4");
    title.textContent = item.job_position;

    const exp = document.createElement("p");
    exp.textContent = `${item.job_experience} Years of Experience`;

    const stack = document.createElement("p");
    stack.textContent = item.job_desc;

    const created = document.createElement("p");
    created.textContent = `Created At: ${item.created_at || "-"}`;

    const actions = document.createElement("div");
    actions.className = "card-actions";

    const fbBtn = document.createElement("button");
    fbBtn.type = "button";
    fbBtn.className = "btn btn-outline btn-sm";
    fbBtn.textContent = "Feedback";
    fbBtn.addEventListener("click", () => openFeedback(item.mock_id));

    const startBtn = document.createElement("button");
    startBtn.type = "button";
    startBtn.className = "btn btn-primary btn-sm";
    startBtn.textContent = "Start";
    startBtn.addEventListener("click", () => openInterview(item.mock_id));

    actions.append(fbBtn, startBtn);
    card.append(title, exp, stack, created, actions);
    container.appendChild(card);
  }
}

async function openInterview(mockId) {
  try {
    const data = await apiFetch(`/api/interviews/${mockId}`);
    state.currentInterview = data.interview;
    state.currentQuestions = data.questions;
    state.activeQIndex = 0;

    el("session-title").textContent = `${data.interview.job_position} Interview`;
    el("session-meta").textContent = `${data.interview.job_desc} • ${data.interview.job_experience} yrs exp`;
    el("instant-feedback-box").classList.add("hidden");
    el("answer-textarea").value = "";
    renderActiveQuestion();
    switchView("interview");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderActiveQuestion() {
  const tabs = el("question-tabs");
  tabs.innerHTML = "";
  state.currentQuestions.forEach((_, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `q-tab ${idx === state.activeQIndex ? "active" : ""}`;
    btn.textContent = `Question #${idx + 1}`;
    btn.addEventListener("click", () => {
      state.activeQIndex = idx;
      el("answer-textarea").value = "";
      el("instant-feedback-box").classList.add("hidden");
      renderActiveQuestion();
    });
    tabs.appendChild(btn);
  });

  const active = state.currentQuestions[state.activeQIndex];
  el("active-q-badge").textContent = `Question #${state.activeQIndex + 1} of ${state.currentQuestions.length}`;
  el("active-question-text").textContent = active ? active.Question : "";
  el("prev-q-btn").disabled = state.activeQIndex === 0;
  el("next-q-btn").disabled = state.activeQIndex >= state.currentQuestions.length - 1;
}

async function submitCurrentAnswer() {
  const answer = el("answer-textarea").value.trim();
  if (answer.length <= 10) {
    showToast("Please write or record at least 11 characters before submitting.", "error");
    return;
  }

  const active = state.currentQuestions[state.activeQIndex];
  const btn = el("submit-answer-btn");
  btn.disabled = true;
  btn.textContent = "Evaluating...";

  try {
    const res = await apiFetch(`/api/interviews/${state.currentInterview.mock_id}/answer`, {
      method: "POST",
      body: JSON.stringify({
        question: active.Question,
        correctAns: active.Answer,
        userAns: answer,
      }),
    });

    const box = el("instant-feedback-box");
    box.className = `feedback-callout ${Number(res.rating) >= 5 ? "ok" : "bad"}`;
    box.innerHTML = "";
    const heading = document.createElement("strong");
    heading.textContent = `Saved! AI Rating: ${res.rating}/10`;
    const body = document.createElement("p");
    body.className = "mt-sm";
    body.textContent = res.feedback;
    box.append(heading, body);
    box.classList.remove("hidden");

    showToast(`Answer evaluated (${res.rating}/10)`, "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Save & Evaluate Answer";
  }
}

async function openFeedback(mockId) {
  try {
    const data = await apiFetch(`/api/interviews/${mockId}/feedback`);
    const rating = Number(data.overallRating || 0);
    const ratingEl = el("overall-rating-value");
    ratingEl.textContent = `${rating}/10`;
    ratingEl.className = `score-big ${rating >= 5 ? "good" : "low"}`;

    el("feedback-meta").textContent = `${data.interview.job_position} (${data.interview.job_experience} yrs) • ${data.interview.job_desc}`;

    const list = el("feedback-list");
    list.innerHTML = "";

    if (!data.answers || data.answers.length === 0) {
      const empty = document.createElement("div");
      empty.className = "panel";
      empty.textContent = "No evaluated answers recorded yet for this interview. Start the interview to answer questions.";
      list.appendChild(empty);
    } else {
      data.answers.forEach((item, idx) => {
        const details = document.createElement("details");
        details.className = "accordion-item";
        if (idx === 0) details.open = true;

        const summary = document.createElement("summary");
        summary.textContent = `Q${idx + 1}. ${item.question} (Rating: ${item.rating}/10)`;

        const body = document.createElement("div");
        body.className = "accordion-body";

        const yourAns = document.createElement("div");
        yourAns.className = "fb-block fb-user";
        yourAns.innerHTML = "<strong>Your Answer: </strong>";
        yourAns.append(document.createTextNode(item.user_ans || ""));

        const modelAns = document.createElement("div");
        modelAns.className = "fb-block fb-correct";
        modelAns.innerHTML = "<strong>Model Answer: </strong>";
        modelAns.append(document.createTextNode(item.correct_ans || ""));

        const note = document.createElement("div");
        note.className = "fb-block fb-note";
        note.innerHTML = "<strong>Feedback: </strong>";
        note.append(document.createTextNode(item.feedback || ""));

        body.append(yourAns, modelAns, note);
        details.append(summary, body);
        list.appendChild(details);
      });
    }

    switchView("feedback");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadQuestionBanks() {
  state.qbanks = await apiFetch("/api/questions");
  const container = el("qbank-list");
  container.innerHTML = "";

  if (state.qbanks.length === 0) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "No saved question sets yet. Click '+ Add New Questions' to generate one.";
    container.appendChild(p);
    return;
  }

  for (const item of state.qbanks) {
    const card = document.createElement("div");
    card.className = "item-card";

    const title = document.createElement("h4");
    title.textContent = `${item.job_position} @ ${item.company}`;

    const meta = document.createElement("p");
    meta.textContent = `${item.type_question} • ${item.job_experience} yrs exp`;

    const created = document.createElement("p");
    created.textContent = `Created At: ${item.created_at || "-"}`;

    const actions = document.createElement("div");
    actions.className = "card-actions";
    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.className = "btn btn-primary btn-sm";
    openBtn.textContent = "Open Questions";
    openBtn.addEventListener("click", () => openQuestionBankDetail(item.mock_id));

    actions.appendChild(openBtn);
    card.append(title, meta, created, actions);
    container.appendChild(card);
  }
}

async function openQuestionBankDetail(mockId) {
  try {
    const data = await apiFetch(`/api/questions/${mockId}`);
    const qs = data.questionSet;
    el("qbank-detail-title").textContent = `${qs.job_position} @ ${qs.company}`;
    el("qbank-detail-meta").textContent = `${qs.type_question} • ${qs.job_desc} • ${qs.job_experience} yrs exp`;

    const list = el("qbank-detail-items");
    list.innerHTML = "";
    data.questions.forEach((item, idx) => {
      const details = document.createElement("details");
      details.className = "accordion-item";
      const summary = document.createElement("summary");
      summary.textContent = `Q${idx + 1}. ${item.Question}`;
      const body = document.createElement("div");
      body.className = "accordion-body";
      body.textContent = item.Answer;
      details.append(summary, body);
      list.appendChild(details);
    });

    el("qbank-detail-panel").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadQuiz() {
  state.quizData = await apiFetch("/api/quiz");
  state.quizIndex = 0;
  renderQuiz();
}

function renderQuiz() {
  const { progress, courses, challenges } = state.quizData;
  el("quiz-points").textContent = progress.points;
  el("quiz-hearts").textContent = progress.hearts;
  el("stat-points").textContent = progress.points;
  el("stat-hearts").textContent = progress.hearts;

  const selector = el("course-selector");
  selector.innerHTML = "";
  for (const c of courses) {
    const card = document.createElement("div");
    card.className = "item-card";
    const h = document.createElement("h4");
    h.textContent = c.title;
    const active = c.id === progress.active_course_id;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `btn btn-sm mt-sm ${active ? "btn-primary" : "btn-outline"}`;
    btn.textContent = active ? "Active Course" : "Switch Course";
    btn.addEventListener("click", async () => {
      state.quizData = await apiFetch("/api/quiz/select-course", {
        method: "POST",
        body: JSON.stringify({ courseId: c.id }),
      });
      state.quizIndex = 0;
      renderQuiz();
    });
    card.append(h, btn);
    selector.appendChild(card);
  }

  const ch = challenges[state.quizIndex];
  const banner = el("quiz-result-banner");
  banner.classList.add("hidden");
  el("quiz-next-btn").classList.add("hidden");

  if (!ch) {
    el("quiz-question-text").textContent = "No challenges available for this course.";
    el("quiz-options").innerHTML = "";
    return;
  }

  el("quiz-unit-label").textContent = `${ch.unitTitle} • ${ch.lessonTitle}`;
  el("quiz-counter").textContent = `Challenge ${state.quizIndex + 1} of ${challenges.length}`;
  el("quiz-question-text").textContent = ch.question;

  const optsContainer = el("quiz-options");
  optsContainer.innerHTML = "";
  for (const opt of ch.options) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "quiz-opt-btn";
    btn.textContent = opt.text;
    btn.addEventListener("click", () => handleQuizAnswer(ch.id, opt.id));
    optsContainer.appendChild(btn);
  }
}

async function handleQuizAnswer(challengeId, optionId) {
  try {
    const res = await apiFetch("/api/quiz/answer", {
      method: "POST",
      body: JSON.stringify({ challengeId, optionId }),
    });
    state.quizData.progress = res.progress;
    el("quiz-points").textContent = res.progress.points;
    el("quiz-hearts").textContent = res.progress.hearts;
    el("stat-points").textContent = res.progress.points;
    el("stat-hearts").textContent = res.progress.hearts;

    document.querySelectorAll(".quiz-opt-btn").forEach((b) => (b.disabled = true));
    const banner = el("quiz-result-banner");
    banner.className = `feedback-callout mt-md ${res.correct ? "ok" : "bad"}`;
    banner.textContent = res.correct
      ? "Correct! +10 XP earned."
      : `Incorrect. Correct answer: ${res.correctOptionText}`;
    banner.classList.remove("hidden");
    el("quiz-next-btn").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function toggleWebcam() {
  const video = el("webcam-video");
  const placeholder = el("webcam-placeholder");
  const btn = el("webcam-toggle-btn");

  if (state.webcamStream) {
    state.webcamStream.getTracks().forEach((t) => t.stop());
    state.webcamStream = null;
    video.srcObject = null;
    video.classList.add("hidden");
    placeholder.classList.remove("hidden");
    btn.textContent = "Enable WebCam";
    return;
  }

  if (!navigator.mediaDevices?.getUserMedia) {
    showToast("Webcam API is unavailable in this browser context.", "error");
    return;
  }

  navigator.mediaDevices
    .getUserMedia({ video: true, audio: false })
    .then((stream) => {
      state.webcamStream = stream;
      video.srcObject = stream;
      video.classList.remove("hidden");
      placeholder.classList.add("hidden");
      btn.textContent = "Close WebCam";
    })
    .catch(() => {
      showToast("Could not access webcam. Check browser permissions.", "error");
    });
}

function toggleVoiceRecording() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    showToast("Browser speech recognition unavailable — type your answer directly.", "info");
    return;
  }

  const btn = el("voice-record-btn");
  if (state.isRecording && state.recognition) {
    state.recognition.stop();
    state.isRecording = false;
    btn.textContent = "Record Voice Answer";
    return;
  }

  const rec = new SpeechRec();
  rec.lang = "en-US";
  rec.continuous = true;
  rec.interimResults = false;
  rec.onresult = (event) => {
    let transcript = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      transcript += event.results[i][0].transcript + " ";
    }
    const ta = el("answer-textarea");
    ta.value = `${ta.value} ${transcript}`.trim();
  };
  rec.onerror = () => {
    state.isRecording = false;
    btn.textContent = "Record Voice Answer";
    showToast("Voice capture stopped or denied.", "error");
  };
  rec.onend = () => {
    state.isRecording = false;
    btn.textContent = "Record Voice Answer";
  };

  state.recognition = rec;
  state.isRecording = true;
  btn.textContent = "Stop Recording...";
  rec.start();
}

function initEvents() {
  el("brand-btn").addEventListener("click", () => {
    switchView(state.user ? "dashboard" : "auth");
  });

  el("header-login-btn").addEventListener("click", () => switchView("auth"));
  el("tab-login").addEventListener("click", () => setAuthTab("login"));
  el("tab-signup").addEventListener("click", () => setAuthTab("signup"));

  document.querySelectorAll(".toggle-pw").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = el(btn.dataset.target);
      const hidden = input.type === "password";
      input.type = hidden ? "text" : "password";
      btn.textContent = hidden ? "Hide" : "Show";
    });
  });

  el("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    setAuthError("");
    const btn = el("login-submit-btn");
    btn.disabled = true;
    btn.textContent = "Logging in...";
    try {
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: el("login-email").value,
          password: el("login-password").value,
        }),
      });
      updateAuthUI(res.user);
      e.target.reset();
      showToast(`Welcome back, ${res.user.name}!`, "success");
      switchView("dashboard");
    } catch (err) {
      setAuthError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Log In";
    }
  });

  el("signup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    setAuthError("");
    const btn = el("signup-submit-btn");
    btn.disabled = true;
    btn.textContent = "Creating account...";
    try {
      const res = await apiFetch("/api/auth/signup", {
        method: "POST",
        body: JSON.stringify({
          name: el("signup-name").value,
          email: el("signup-email").value,
          password: el("signup-password").value,
        }),
      });
      updateAuthUI(res.user);
      e.target.reset();
      showToast(`Account created! Welcome, ${res.user.name}.`, "success");
      switchView("dashboard");
    } catch (err) {
      setAuthError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Create Account";
    }
  });

  el("demo-login-btn").addEventListener("click", async () => {
    setAuthError("");
    try {
      const res = await apiFetch("/api/auth/demo", { method: "POST" });
      updateAuthUI(res.user);
      showToast("Signed in as Demo Candidate!", "success");
      switchView("dashboard");
    } catch (err) {
      setAuthError(err.message);
    }
  });

  el("logout-btn").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore logout network hiccups and clear local UI state
    }
    updateAuthUI(null);
    switchView("auth");
    showToast("Logged out.", "info");
  });

  document.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.nav));
  });

  document.querySelectorAll("[data-close-dialog]").forEach((btn) => {
    btn.addEventListener("click", () => el(btn.dataset.closeDialog).close());
  });

  el("add-interview-card").addEventListener("click", () => el("new-interview-dialog").showModal());
  el("hero-start-btn").addEventListener("click", () => el("new-interview-dialog").showModal());
  el("add-qbank-card").addEventListener("click", () => el("new-qbank-dialog").showModal());

  el("open-settings-btn").addEventListener("click", async () => {
    try {
      const s = await apiFetch("/api/settings");
      el("set-name").value = s.userName;
      el("set-email").value = s.userEmail;
      el("set-key").value = "";
      el("set-key-status").textContent = s.hasApiKey ? `(current: ${s.maskedApiKey})` : "(not configured)";
      el("settings-dialog").showModal();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el("theme-toggle").addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    localStorage.setItem("theme", next);
  });

  el("new-interview-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = el("ni-submit-btn");
    btn.disabled = true;
    btn.textContent = "Generating From AI...";
    try {
      const res = await apiFetch("/api/interviews", {
        method: "POST",
        body: JSON.stringify({
          jobPosition: el("ni-position").value,
          jobDesc: el("ni-desc").value,
          jobExperience: el("ni-exp").value,
        }),
      });
      el("new-interview-dialog").close();
      e.target.reset();
      showToast("Mock interview generated!", "success");
      await openInterview(res.mockId);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Start Interview";
    }
  });

  el("new-qbank-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = el("qb-submit-btn");
    btn.disabled = true;
    btn.textContent = "Generating...";
    try {
      const res = await apiFetch("/api/questions", {
        method: "POST",
        body: JSON.stringify({
          jobPosition: el("qb-position").value,
          jobDesc: el("qb-desc").value,
          typeQuestion: el("qb-type").value,
          company: el("qb-company").value,
          jobExperience: el("qb-exp").value,
        }),
      });
      el("new-qbank-dialog").close();
      e.target.reset();
      showToast("Question bank created!", "success");
      await loadQuestionBanks();
      await openQuestionBankDetail(res.mockId);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Generate Questions";
    }
  });

  el("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      userName: el("set-name").value,
      userEmail: el("set-email").value,
    };
    const keyVal = el("set-key").value.trim();
    if (keyVal) payload.geminiApiKey = keyVal;

    try {
      const updated = await apiFetch("/api/settings", { method: "POST", body: JSON.stringify(payload) });
      updateAuthUI({ ...(state.user || {}), name: updated.userName, email: updated.userEmail });
      el("settings-dialog").close();
      showToast("Settings saved", "success");
      await loadDashboard();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  el("tts-btn").addEventListener("click", () => {
    const q = state.currentQuestions[state.activeQIndex];
    if (q && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(new SpeechSynthesisUtterance(q.Question));
    } else {
      showToast("Text-to-speech is not supported in this browser.", "error");
    }
  });

  el("prev-q-btn").addEventListener("click", () => {
    if (state.activeQIndex > 0) {
      state.activeQIndex--;
      el("answer-textarea").value = "";
      el("instant-feedback-box").classList.add("hidden");
      renderActiveQuestion();
    }
  });

  el("next-q-btn").addEventListener("click", () => {
    if (state.activeQIndex < state.currentQuestions.length - 1) {
      state.activeQIndex++;
      el("answer-textarea").value = "";
      el("instant-feedback-box").classList.add("hidden");
      renderActiveQuestion();
    }
  });

  el("submit-answer-btn").addEventListener("click", submitCurrentAnswer);
  el("finish-interview-btn").addEventListener("click", () => openFeedback(state.currentInterview.mock_id));
  el("webcam-toggle-btn").addEventListener("click", toggleWebcam);
  el("voice-record-btn").addEventListener("click", toggleVoiceRecording);
  el("close-qbank-detail").addEventListener("click", () => el("qbank-detail-panel").classList.add("hidden"));

  el("quiz-next-btn").addEventListener("click", () => {
    const total = state.quizData.challenges.length;
    state.quizIndex = (state.quizIndex + 1) % total;
    renderQuiz();
  });

  el("refill-hearts-btn").addEventListener("click", async () => {
    const res = await apiFetch("/api/quiz/refill", { method: "POST" });
    state.quizData.progress = res.progress;
    renderQuiz();
    showToast("Hearts refilled to 5!", "success");
  });

  el("pro-plan-btn").addEventListener("click", () => {
    showToast("Local Pro features are unlocked in your self-hosted workspace!", "success");
  });

  el("newsletter-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/newsletter", {
        method: "POST",
        body: JSON.stringify({
          name: el("nl-name").value,
          email: el("nl-email").value,
          message: el("nl-message").value,
        }),
      });
      e.target.reset();
      showToast("Message saved!", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

(async function bootstrap() {
  const savedTheme = localStorage.getItem("theme");
  if (savedTheme) {
    document.documentElement.setAttribute("data-theme", savedTheme);
  }
  initEvents();
  try {
    const health = await loadHealth();
    if (health.authenticated) {
      switchView("dashboard");
    } else {
      switchView("auth");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
})();
