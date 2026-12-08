document.addEventListener("DOMContentLoaded", async () => {
  const select = document.getElementById("student-select");
  const saveButton = document.getElementById("save");
  const status = document.getElementById("status");
  const current = document.getElementById("current");

  // Bundled roster — keep this in sync with backend/data/student_directory.csv
  const res = await fetch(chrome.runtime.getURL("students.json"));
  const students = await res.json();

  students.forEach((s) => {
    const opt = document.createElement("option");
    opt.value = s.email;
    opt.textContent = `${s.name} (${s.email})`;
    select.appendChild(opt);
  });

  chrome.storage.sync.get(["studentEmail", "studentName"], (result) => {
    if (result.studentEmail) {
      select.value = result.studentEmail;
      current.textContent = `Currently reporting as: ${result.studentName}`;
    }
  });

  saveButton.addEventListener("click", () => {
    const email = select.value;
    if (!email) {
      status.textContent = "Please select your name first.";
      status.style.color = "#D64545";
      return;
    }
    const student = students.find((s) => s.email === email);
    chrome.storage.sync.set(
      { studentEmail: student.email, studentName: student.name },
      () => {
        status.style.color = "#227A5A";
        status.textContent = `Saved. Reporting activity as ${student.name}.`;
        current.textContent = `Currently reporting as: ${student.name}`;
        chrome.action.setBadgeText({ text: "" });
      }
    );
  });
});
