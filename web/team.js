const team = [
  { name: "OMAR ADEL OMAR AL-KHADER", studentNumber: "" },
  { name: "HACHIM SALEH ABAKAR", studentNumber: "" }
];

document.addEventListener("DOMContentLoaded", () => {
  const people = document.getElementById("people");
  if (!people) return;
  people.replaceChildren();
  Object.assign(people.style, {
    display: "flex", flexWrap: "wrap", gap: "2px 18px",
    maxWidth: "100%", lineHeight: "1.5", fontSize: "12px"
  });
  for (const member of team) {
    const item = document.createElement("span");
    const name = document.createElement("b");
    name.textContent = member.name;
    name.style.color = "#10544d";
    name.style.fontWeight = "600";
    item.append(name);
    if (member.studentNumber) {
      const number = document.createElement("span");
      number.textContent = "(" + member.studentNumber + ")";
      number.style.whiteSpace = "nowrap";
      item.append(" ", number);
    }
    people.append(item);
  }
}, { once: true });
