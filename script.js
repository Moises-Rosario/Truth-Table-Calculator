function insert(value) {
    const input = document.getElementById("expression");
    input.value += value;
    input.focus();
}

function clearExpression() {
    document.getElementById("expression").value = "";
    document.getElementById("table-container").innerHTML = "";
}

function backspace() {
    let input = document.getElementById("expression");
    input.value = input.value.slice(0, -1);
}

async function generateTable() {
    const expr = document.getElementById("expression").value.trim();
    const container = document.getElementById("table-container");
    const descending = document.getElementById("orderToggle").checked; // NEW

    container.innerHTML = "";

    if (!expr) {
        container.innerHTML = `<p style="color:#b00">Please enter a logical expression.</p>`;
        return;
    }

    container.innerHTML = "<p>Generating truth table...</p>";

    try {
        const res = await fetch("/generate", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
                expression: expr,
                descending: descending   // NEW
            })
        });

        const data = await res.json();
        container.innerHTML = "";

        if (!res.ok || data.error) {
            container.innerHTML = `<p style="color:#b00">${data.error || "Server error"}</p>`;
            return;
        }

        const table = document.createElement("table");
        const header = table.insertRow();

        data.variables.concat("Result").forEach(col => {
            const th = document.createElement("th");
            th.textContent = col;
            header.appendChild(th);
        });

        data.rows.forEach(row => {
            const tr = table.insertRow();
            data.variables.concat("Result").forEach(col => {
                const td = tr.insertCell();
                td.textContent = row[col] ? "T" : "F";
            });
        });

        container.appendChild(table);

    } catch (err) {
        container.innerHTML = `<p style="color:#b00">Network error: ${err.message}</p>`;
    }
}
