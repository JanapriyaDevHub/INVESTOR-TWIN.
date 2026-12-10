
document.addEventListener("DOMContentLoaded", () => {

    // MOBILE NAVIGATION
    const menuToggle = document.getElementById("menuToggle");
    const navLinks = document.getElementById("navLinks");

    if (menuToggle && navLinks) {
        menuToggle.addEventListener("click", () => {
            navLinks.classList.toggle("open");
        });
    }

    // SCROLL REVEAL
    const revealElements = document.querySelectorAll(
        ".engine-card, .process-item, .trust-panel, .section-heading"
    );

    revealElements.forEach(element => element.classList.add("reveal"));

    if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver(entries => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("visible");
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });

        revealElements.forEach(element => observer.observe(element));
    } else {
        revealElements.forEach(element => element.classList.add("visible"));
    }

    function showAuthMessage(element, message, type) {
        if (!element) return;
        element.textContent = message;
        element.className = "auth-message show " + type;
    }

    // SIGNUP
    const signupForm = document.getElementById("signupForm");

    if (signupForm) {
        signupForm.addEventListener("submit", async event => {
            event.preventDefault();

            const button = document.getElementById("signupButton");
            const message = document.getElementById("signupMessage");

            const name = document.getElementById("name").value.trim();
            const email = document.getElementById("email").value.trim();
            const password = document.getElementById("password").value;
            const confirmPassword = document.getElementById("confirmPassword").value;
            const terms = document.getElementById("terms").checked;

            if (password !== confirmPassword) {
                showAuthMessage(message, "Passwords do not match.", "error");
                return;
            }

            if (!terms) {
                showAuthMessage(message, "Please accept the educational-use notice.", "error");
                return;
            }

            button.disabled = true;
            button.textContent = "Creating account...";

            try {
                const response = await fetch("/api/signup", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ name, email, password })
                });

                const result = await response.json();

                if (!response.ok || !result.success) {
                    showAuthMessage(message, result.message || "Signup failed.", "error");
                    button.disabled = false;
                    button.innerHTML = 'Create Account <span>↗</span>';
                    return;
                }

                window.location.replace(result.redirect || "/profile");

            } catch (error) {
                showAuthMessage(message, "Server connection failed.", "error");
                button.disabled = false;
                button.innerHTML = 'Create Account <span>↗</span>';
            }
        });
    }

    // LOGIN
    const loginForm = document.getElementById("loginForm");

    if (loginForm) {
        loginForm.addEventListener("submit", async event => {
            event.preventDefault();

            const button = document.getElementById("loginButton");
            const message = document.getElementById("loginMessage");

            const email = document.getElementById("email").value.trim();
            const password = document.getElementById("password").value;

            if (button.disabled) return;

            button.disabled = true;
            button.textContent = "Checking account...";

            try {
                const response = await fetch("/api/login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email, password })
                });

                const result = await response.json();

                if (!response.ok || !result.success) {
                    showAuthMessage(
                        message,
                        result.message || "Invalid email or password.",
                        "error"
                    );

                    button.disabled = false;
                    button.innerHTML = 'Log In Securely <span>↗</span>';
                    return;
                }

                showAuthMessage(message, "Login successful. Redirecting...", "success");

                window.location.replace(result.redirect || "/dashboard");

            } catch (error) {
                showAuthMessage(
                    message,
                    "Unable to connect to server. Please try again.",
                    "error"
                );

                button.disabled = false;
                button.innerHTML = 'Log In Securely <span>↗</span>';
            }
        });
    }
});
