"""The moon / sun button, top right on every page.

It changes two things in the browser, without reloading the page:
  - data-theme on <html>: our own colours (ui/tokens_dark.css)
  - Streamlit's own theme, for inputs and tables. Streamlit has no command for this,
    so the button clicks the switch in Streamlit's menu, which we keep hidden.
The choice is remembered in the browser.
"""

import streamlit as st

_CSS = """
.theme-switch { width: 40px; height: 40px; display: grid; place-items: center; padding: 0; cursor: pointer; border-radius: 999px;
                border: 1px solid var(--line2); background: var(--card); color: var(--fg); box-shadow: var(--shadow);
                transition: transform .15s ease, border-color .15s ease; }
.theme-switch:hover { border-color: var(--fg); transform: translateY(-1px); }
.theme-switch .sun, [data-theme="dark"] .theme-switch .moon { display: none; }
[data-theme="dark"] .theme-switch .sun { display: block; }
"""

_HTML = """
<button class="theme-switch" type="button">
  <svg class="moon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>
  <svg class="sun" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
       stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>
       <path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M5 19l1.4-1.4M17.6 6.4L19 5"/></svg>
</button>
"""

_JS = """
const KEY = "control-tower-theme", root = document.documentElement;
const find = id => document.querySelector(`[data-testid="${id}"]`);

async function streamlitTheme(name) {
  for (let i = 0; i < 40 && !find("stMainMenuButton"); i++) await new Promise(r => setTimeout(r, 50));
  const menu = find("stMainMenuButton");
  if (!menu) return;
  if (!find("stMainMenuPopover")) menu.click();
  for (let i = 0; i < 20 && !find("stMainMenuItem-theme-" + name); i++) await new Promise(r => setTimeout(r, 25));
  const item = find("stMainMenuItem-theme-" + name);
  if (item && item.getAttribute("aria-checked") !== "true") item.click();
  await new Promise(r => setTimeout(r, 50));
  if (find("stMainMenuPopover")) menu.click();
}

export default function ({ parentElement }) {
  const button = parentElement.querySelector("button");
  const show = theme => {
    root.dataset.theme = theme;
    button.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
    button.title = button.getAttribute("aria-label");
  };
  const set = theme => { show(theme); streamlitTheme(theme === "dark" ? "Dark" : "Light"); };
  const saved = localStorage.getItem(KEY) === "dark" ? "dark" : "light";
  if (root.dataset.theme !== saved) set(saved); else show(saved);
  button.onclick = () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem(KEY, next);
    set(next);
  };
}
"""

_component = st.components.v2.component("theme_button", html=_HTML, css=_CSS, js=_JS, isolate_styles=False)


def theme_button() -> None:
    with st.container(key="theme_button"):
        _component(key="theme_switch")
