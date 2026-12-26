/*
 * Renders the Reports page charts (category doughnut +
 * monthly income/expense bars) using Chart.js.
 *
 * Data is read from the #reports-chart-data JSON script
 * tag rendered server-side in reports/index.html.
 */

document.addEventListener("DOMContentLoaded", function () {

    var dataEl = document.getElementById("reports-chart-data");

    if (!dataEl || typeof Chart === "undefined") {
        return;
    }

    var data;

    try {
        data = JSON.parse(dataEl.textContent);
    } catch (err) {
        console.error("Could not parse chart data:", err);
        return;
    }

    var rootStyles = getComputedStyle(document.documentElement);

    function cssVar(name, fallback) {
        var value = rootStyles.getPropertyValue(name).trim();
        return value || fallback;
    }

    var accent = cssVar("--accent", "#54c7ed");
    var danger = cssVar("--danger", "#ff8998");
    var mutedColor = cssVar("--muted", "#9bb8c9");
    var gridColor = "rgba(255, 255, 255, 0.08)";

    var palette = [
        accent, danger, "#a78bfa", "#fbbf24",
        "#34d399", "#f472b6", "#60a5fa", "#fb923c",
        "#4ade80", "#c084fc"
    ];

    Chart.defaults.color = mutedColor;
    Chart.defaults.font.family =
        "Inter, 'Segoe UI', Arial, sans-serif";
    Chart.defaults.font.size = 11;

    function formatRupees(value) {
        return "\u20B9" + Number(value).toLocaleString("en-IN", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }

    // ------------------------------
    // Category breakdown (doughnut)
    // ------------------------------

    var categoryCanvas = document.getElementById("categoryChart");

    if (
        categoryCanvas &&
        data.categories &&
        data.categories.labels.length
    ) {
        new Chart(categoryCanvas, {
            type: "doughnut",
            data: {
                labels: data.categories.labels,
                datasets: [{
                    data: data.categories.amounts,
                    backgroundColor: data.categories.labels.map(
                        function (_, i) {
                            return palette[i % palette.length];
                        }
                    ),
                    borderColor: "rgba(0, 0, 0, 0)",
                    borderWidth: 2,
                    hoverOffset: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "62%",
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { boxWidth: 10, padding: 14 }
                    },
                    tooltip: {
                        callbacks: {
                            label: function (ctx) {
                                return (
                                    ctx.label + ": " +
                                    formatRupees(ctx.parsed)
                                );
                            }
                        }
                    }
                }
            }
        });
    }

    // ------------------------------
    // Monthly trends (bar)
    // ------------------------------

    var trendsCanvas = document.getElementById("trendsChart");

    if (
        trendsCanvas &&
        data.monthly &&
        data.monthly.labels.length
    ) {
        new Chart(trendsCanvas, {
            type: "bar",
            data: {
                labels: data.monthly.labels,
                datasets: [
                    {
                        label: "Income",
                        data: data.monthly.income,
                        backgroundColor: accent,
                        borderRadius: 6,
                        maxBarThickness: 28
                    },
                    {
                        label: "Expenses",
                        data: data.monthly.expenses,
                        backgroundColor: danger,
                        borderRadius: 6,
                        maxBarThickness: 28
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: {
                        grid: { display: false }
                    },
                    y: {
                        beginAtZero: true,
                        grid: { color: gridColor },
                        ticks: {
                            callback: function (value) {
                                return (
                                    "\u20B9" +
                                    Number(value).toLocaleString("en-IN")
                                );
                            }
                        }
                    }
                },
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { boxWidth: 10, padding: 14 }
                    },
                    tooltip: {
                        callbacks: {
                            label: function (ctx) {
                                return (
                                    ctx.dataset.label + ": " +
                                    formatRupees(ctx.parsed.y)
                                );
                            }
                        }
                    }
                }
            }
        });
    }

});
