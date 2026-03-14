(() => {
  const payloadNode = document.getElementById("chart-payload");
  const chartNode = document.getElementById("stock-chart");
  if (!payloadNode || !chartNode || !window.echarts) {
    return;
  }

  let payload = {};
  try {
    payload = JSON.parse(payloadNode.textContent || "{}");
  } catch (_error) {
    payload = {};
  }

  if (!payload.dates || !payload.candles || payload.dates.length === 0) {
    chartNode.innerHTML = "<p>暂无图表数据</p>";
    return;
  }

  const chart = echarts.init(chartNode);
  chart.setOption({
    tooltip: { trigger: "axis" },
    legend: { data: ["K线", "MA20", "MA60"] },
    xAxis: {
      type: "category",
      data: payload.dates,
      boundaryGap: false,
    },
    yAxis: { scale: true },
    series: [
      {
        name: "K线",
        type: "candlestick",
        data: payload.candles,
      },
      {
        name: "MA20",
        type: "line",
        data: payload.ma20,
        smooth: true,
        showSymbol: false,
      },
      {
        name: "MA60",
        type: "line",
        data: payload.ma60,
        smooth: true,
        showSymbol: false,
      },
    ],
  });
})();
