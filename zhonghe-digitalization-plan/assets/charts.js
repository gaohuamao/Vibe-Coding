(function () {
  var style = getComputedStyle(document.documentElement);
  var accent = style.getPropertyValue('--accent').trim();
  var accent2 = style.getPropertyValue('--accent2').trim();
  var ink = style.getPropertyValue('--ink').trim();
  var muted = style.getPropertyValue('--muted').trim();
  var rule = style.getPropertyValue('--rule').trim();
  var bg2 = style.getPropertyValue('--bg2').trim();

  // --- Chart: hiring ramp ---
  var el = document.getElementById('chart-hiring');
  if (el) {
    var chart = echarts.init(el, null, { renderer: 'svg' });
    chart.setOption({
      animation: false,
      tooltip: { trigger: 'axis', appendToBody: true },
      grid: { left: 50, right: 30, top: 40, bottom: 40 },
      xAxis: {
        type: 'category',
        data: ['现状', '1个月', '3个月', '6个月', '12个月'],
        axisLabel: { color: muted },
        axisLine: { lineStyle: { color: rule } }
      },
      yAxis: {
        type: 'value',
        name: '人数',
        minInterval: 1,
        axisLabel: { color: muted },
        splitLine: { lineStyle: { color: rule } }
      },
      series: [
        {
          name: '内部员工',
          type: 'bar',
          stack: 'total',
          itemStyle: { color: accent },
          data: [1, 2, 3, 3, 3]
        },
        {
          name: '新增岗位',
          type: 'bar',
          stack: 'total',
          itemStyle: { color: accent2 },
          data: [0, 1, 2, 4, 5]
        },
        {
          name: '累计人数',
          type: 'line',
          symbol: 'circle',
          symbolSize: 8,
          lineStyle: { color: ink, width: 2 },
          itemStyle: { color: ink },
          label: { show: true, color: ink, fontWeight: 700 },
          data: [1, 3, 5, 7, 8]
        }
      ]
    });
    window.addEventListener('resize', function () { chart.resize(); });
  }
})();
