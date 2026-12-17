// Shared sign-in for employee-login.html and reviewer-login.html.
// The page says which role it is for (data-role on <body>). After Supabase signs
// the user in, the verified role from /api/me decides whether they stay signed in.
import {
  getVerifiedProfile,
  restoreSession,
  signInWithPassword,
  signOut,
  signUpWithPassword,
} from "../../services/auth_service.js";
import { ROLE_LABELS, escapeHtml } from "../../utils/format.js";
import { ROUTES } from "../../routes/routes.js";

const pageRole = document.body.dataset.role;
const otherPage = pageRole === "employee" ? ROUTES.reviewerLogin : ROUTES.employeeLogin;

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
if (signupForm) {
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
