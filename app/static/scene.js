function showLastLine() {
  const log = document.querySelector(".transcript");
  if (log) log.scrollTop = log.scrollHeight;
}
showLastLine();

document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.matches(".turn-form, .hint-form")) return;
  event.preventDefault();
  const askingHint = form.matches(".hint-form");
  const turnForm = document.querySelector(".turn-form");
  const field = turnForm.elements.message;
  const draft = field.value;
  const button = form.querySelector("button");
  const status = turnForm.querySelector(".send-status");
  if (button.disabled || field.readOnly) return;
  if (!askingHint && !field.value.trim()) {
    status.textContent = "Введите реплику на английском.";
    field.focus();
    return;
  }
  const body = new URLSearchParams(new FormData(form));
  field.readOnly = true;
  button.disabled = true;
  status.textContent = askingHint ? "Открываем подсказку…" : "Ожидаем ответ…";
  try {
    const response = await fetch(form.action, {method: "POST", body});
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.detail || "Не удалось получить ответ. Повторите отправку.");
    }
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const updated = page.getElementById("investigation");
    if (!updated) throw new Error("Не удалось обновить сцену. Перезагрузите страницу.");
    document.getElementById("investigation").replaceWith(updated);
    if (askingHint && updated.querySelector("#message")) updated.querySelector("#message").value = draft;
    showLastLine();
    updated.querySelector("#message")?.focus({preventScroll:true});
  } catch (error) {
    status.textContent = error instanceof TypeError ? "Соединение прервано. Повторите отправку." : error.message;
    button.disabled = false;
    button.textContent = "Повторить отправку";
    field.readOnly = false;
  }
});

