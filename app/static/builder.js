// The text input remains usable with a keyboard and when scripting is disabled.
for (const bank of document.querySelectorAll(".word-bank")) {
  const input = bank.closest("fieldset").querySelector("input[name=answer]");
  for (const token of bank.querySelectorAll("span")) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = token.textContent;
    button.addEventListener("click", () => {
      input.value = [input.value.trim(), button.textContent].filter(Boolean).join(" ");
    });
    token.replaceWith(button);
  }
}

