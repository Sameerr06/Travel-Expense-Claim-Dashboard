// Shared sign-in page (signin.html), shown at /employee and /reviewer.
// The address says which role the page is for. After Supabase signs the user
// in, the verified role from /api/me decides whether they stay signed in.
import {
  getVerifiedProfile,
  restoreSession,
  signInWithPassword,
  signOut,
  signUpWithPassword,
} from "../../services/auth_service.js";
import { ROLE_LABELS, escapeHtml } from "../../utils/format.js";
import { ROUTES } from "../../routes/routes.js";

// Address segment -> the role that page signs in.
const ROLE_ADDRESSES = { employee: "employee", reviewer: "finance_reviewer" };

// Wording for each version of the page. Only text: the role itself is checked
// by the backend after sign-in.
const PAGE_TEXT = {
  employee: {
    title: "Employee Sign In — Travel & Expense Review",
    tag: "Employee",
    heading: "Employee sign in",
    lead: "Submit expense claims and track their review.",
    otherRole: "Finance reviewer?",
    otherPage: ROUTES.reviewerLogin,
  },
  finance_reviewer: {
    title: "Reviewer Sign In — Travel & Expense Review",
    tag: "Finance reviewer",
    heading: "Reviewer sign in",
    lead: "Review submitted claims against the expense policy.",
    otherRole: "Employee?",
    otherPage: ROUTES.employeeLogin,
  },
};

const address = window.location.pathname.split("/").filter(Boolean).pop() || "";
const pageRole = Object.hasOwn(ROLE_ADDRESSES, address) ? ROLE_ADDRESSES[address] : null;
if (!pageRole) {
  // signin.html opened directly, or an unknown address: choose a role on the landing page.
  window.location.replace(ROUTES.home);
  throw new Error("No sign-in role in the address");
}
const text = PAGE_TEXT[pageRole];
const otherPage = text.otherPage;

document.title = text.title;
document.getElementById("auth-role").textContent = text.tag;
document.getElementById("login-title").textContent = text.heading;
document.getElementById("login-lead").textContent = text.lead;
document.getElementById("other-role").textContent = text.otherRole;
document.getElementById("other-sign-in").href = otherPage;
document.getElementById("signup-offer").hidden = pageRole !== "employee";
document.getElementById("reviewer-note").hidden = pageRole === "employee";
if (pageRole === "finance_reviewer") document.getElementById("auth-card").classList.add("auth-card-reviewer");

const loginPanel = document.getElementById("login-panel");
const signupPanel = document.getElementById("signup-panel");
const loginForm = document.getElementById("login-form");
const loginEmail = document.getElementById("login-email");
const loginPassword = document.getElementById("login-password");
const loginBtn = document.getElementById("login-btn");
const loginError = document.getElementById("login-error");
const signupForm = document.getElementById("signup-form");
const signupName = document.getElementById("signup-name");
const signupEmail = document.getElementById("signup-email");
const signupPassword = document.getElementById("signup-password");
const signupBtn = document.getElementById("signup-btn");
const signupError = document.getElementById("signup-error");
const signupMessage = document.getElementById("signup-message");
const showSignupBtn = document.getElementById("show-signup-btn");
const showLoginBtn = document.getElementById("show-login-btn");

function wrongPageMessage(role) {
  const label = escapeHtml((ROLE_LABELS[role] || role).toLowerCase());
  const article = /^[aeiou]/.test(label) ? "an" : "a";
  return `This is ${article} ${label} account. <a href="${otherPage}">Use the ${label} sign-in</a> instead.`;
}

// Keep the session only if the verified role matches this page.
async function finishSignIn() {
  const profile = await getVerifiedProfile();
  if (profile.role === pageRole) {
    window.location.assign(ROUTES.home);
    return;
  }
  try {
    // Only this tab's session: the account may be signed in correctly elsewhere.
    await signOut("local");
  } catch {
    // The local session is cleared even if Supabase could not revoke it.
  }
  loginError.innerHTML = wrongPageMessage(profile.role);
}

function showLogin() {
  loginPanel.hidden = false;
  if (signupPanel) signupPanel.hidden = true;
  loginError.textContent = "";
}

function showSignup() {
  loginPanel.hidden = true;
  signupPanel.hidden = false;
  signupError.textContent = "";
  signupMessage.hidden = true;
}

loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  loginError.textContent = "";
  const email = loginEmail.value.trim();
  const password = loginPassword.value;
  if (!email || !password) {
    loginError.textContent = "Enter both email and password.";
    return;
  }

  loginBtn.disabled = true;
  loginBtn.textContent = "Signing in...";
  try {
    await signInWithPassword(email, password);
    loginPassword.value = "";
    await finishSignIn();
  } catch (err) {
    loginError.textContent = err.message || "Sign-in failed.";
  } finally {
    loginBtn.disabled = false;
    loginBtn.textContent = "Sign In";
  }
});

// Only the employee page offers sign-up: new accounts always start as employees.
if (pageRole === "employee") {
  signupForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    signupError.textContent = "";
    signupMessage.hidden = true;
    const fullName = signupName.value.trim();
    const email = signupEmail.value.trim();
    const password = signupPassword.value;
    if (!fullName || !email || password.length < 8) {
      signupError.textContent = "Enter your name, a valid email, and a password of at least 8 characters.";
      return;
    }

    signupBtn.disabled = true;
    try {
      const result = await signUpWithPassword(email, password, fullName);
      signupPassword.value = "";
      if (result.session) {
        await finishSignIn();
      } else {
        showLogin();
        signupMessage.textContent = "Account created. Check your email to confirm the account, then sign in.";
        signupMessage.hidden = false;
        loginEmail.value = email;
      }
    } catch (err) {
      signupError.textContent = err.message || "Account creation failed.";
    } finally {
      signupBtn.disabled = false;
    }
  });
  showSignupBtn.addEventListener("click", showSignup);
  showLoginBtn.addEventListener("click", showLogin);
}

// Someone already signed in goes straight to their workspace.
restoreSession()
  .then((session) => {
    if (session?.access_token) window.location.replace(ROUTES.home);
  })
  .catch(() => {});
