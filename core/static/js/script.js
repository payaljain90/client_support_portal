document.addEventListener("DOMContentLoaded", function () {
  const loginForm = document.querySelector("#loginForm");
  const forgotForm = document.querySelector("#forgotForm");

  // Example: simple front-end validation
  if (loginForm) {
    loginForm.addEventListener("submit", function (e) {
      const email = loginForm.email.value;
      const password = loginForm.password.value;
      if (!email || !password) {
        e.preventDefault();
        alert("Please enter both email and password.");
      }
    });
  }

  if (forgotForm) {
    forgotForm.addEventListener("submit", function (e) {
      const email = forgotForm.email.value;
      if (!email) {
        e.preventDefault();
        alert("Please enter your email.");
      }
    });
  }
});