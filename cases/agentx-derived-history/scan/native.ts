// Calculate with the pinned server-metric implementation used by this specific deployment.
import * as parser from './packages/db/src/etl/compute-chart-series';
import {rate} from './rate';
import {readFileSync} from 'node:fs';
if(process.argv[2]==='keys'){
 console.log(JSON.stringify(parser.CHART_METRIC_KEYS?[...parser.CHART_METRIC_KEYS]:[]));
}else{
 const phases=JSON.parse(readFileSync(process.argv[2],'utf8'));
 if(process.argv[4]==='filter'){
  for(const obj of [phases.metrics,phases.warmup_metrics]){
    for(const k of Object.keys(obj??{}))if(!parser.CHART_METRIC_KEYS.has(k))delete obj[k];
  }
 }
 const args=[phases.metrics, phases.warmup_metrics||{},JSON.parse(process.argv[3])];
 const current=!!parser.computeChartDataFromMetricPhases;
 const chart=current?parser.computeChartDataFromMetricPhases(...args):parser.computeChartSeriesFromMetricPhases(...args);
 const input=current?chart.promptTokenTotals:chart;
 console.log(JSON.stringify({rates:rate(input),totals:current?input:undefined}));
}
