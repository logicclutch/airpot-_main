// The sign-in page. The first person to open it chooses the email and password.

const find = id => document.getElementById(id);
const form = find("login");
const button = form.querySelector(".main-button");
let firstTime = false;

async function send(path, body) {
  const response = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new Error("The server is not running. Start server.py and try again."); });

  const answer = await response.json();
  if (response.ok) return answer;
  throw new Error(typeof answer.detail === "string" ? answer.detail : "Please check the email and password.");
}

// Nobody can sign in yet, so the form creates the first sign-in instead.
function askForFirstSignIn() {
  firstTime = true;
  find("login-title").textContent = "This is the first visit. Choose the email and password you will use from now on.";
  find("name-field").hidden = false;
  form.elements.name.required = true;
  form.elements.password.minLength = 8;
  form.elements.password.autocomplete = "new-password";
  form.elements.password.placeholder = "Create a password, 8 characters or more";
  button.textContent = "Create account";
}

async function start() {
  try {
    const session = await send("/api/session");
    if (session.user) return location.replace("index.html");
    if (session.first_time) askForFirstSignIn();
  } catch (error) {
    find("login-error").textContent = error.message;
  }
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const { name, email, password } = form.elements;
  button.disabled = true;
  find("login-error").textContent = "";
  try {
    if (firstTime) await send("/api/first-user", { name: name.value, email: email.value, password: password.value });
    else await send("/api/login", { email: email.value, password: password.value });
    location.replace("index.html");
  } catch (error) {
    find("login-error").textContent = error.message;
    button.disabled = false;
  }
});

// The eye button shows the password as plain letters, and hides it again.
find("show-password").addEventListener("click", event => {
  const password = form.elements.password;
  const show = password.type === "password";
  password.type = show ? "text" : "password";
  event.currentTarget.setAttribute("aria-pressed", show);
});

// The three buttons under "or" are only for show. This demo signs in with an email and password.
for (const other of document.querySelectorAll(".other-ways button")) {
  other.addEventListener("click", () => {
    find("login-error").textContent = `${other.dataset.name} sign-in is not set up in this demo. Use your email and password.`;
  });
}

start();
