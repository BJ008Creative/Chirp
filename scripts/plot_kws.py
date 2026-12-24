"""Plot the two existing KWS JSON reports without rerunning inference."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


def plot(folder, destination):
    reports = [json.loads((folder / f"{key}.json").read_text(encoding="utf8"))
               for key in ("sherpa", "windows")]
    summaries = [report["summary"] for report in reports]
    colors = ["#087973", "#CE5623"]
    ink = "#192E42"
    fig = plt.figure(figsize=(10, 6.8), facecolor="white")
    fig.text(.055, .925, "Chirp  /  Offline keyword detection", size=22, weight="bold", color=ink)
    fig.legend([Patch(color=c) for c in colors], ["sherpa-onnx", "Windows System.Speech"],
               loc="upper left", bbox_to_anchor=(.045, .90), ncol=2, frameon=False, fontsize=12)
    def bars(x, y, title, values, fmt):
        ax = fig.add_axes([x, y, .4, .13])
        ax.set_title(title, loc="left", fontsize=13, weight="bold", color=ink)
        ax.set_xlim(0, max([1]+[v for v in values if v is not None])*1.48)
        ax.set_ylim(-.5, 1.5)
        ax.axis("off")
        for i, value in enumerate(values):
            ax.barh(1-i, value or 0, height=.64, color=colors[i])
            ax.annotate(fmt.format(value) if value is not None else "No timed hit",
                        (value or 0, 1-i), xytext=(7,0), textcoords="offset points",
                        va="center", fontsize=12, color=ink)
    bars(.055,.625,"First trial · includes startup", [r["trials"][0]["latency_ms"] for r in reports], "{:,.0f} ms")
    bars(.54,.625,"Median detection latency", [s["median_ms"] for s in summaries], "{:,.0f} ms")
    bars(.055,.395,"CPU use · one core = 100%", [s["cpu_percent"] for s in summaries], "{:.2f}%")
    bars(.54,.395,"Peak resident memory", [s["peak_rss_mib"] for s in summaries], "{:.1f} MiB")
    fig.text(.055,.322,"Detection results",fontsize=13,weight="bold",color=ink)
    for i,s in enumerate(summaries):
        y=.265-i*.052
        fig.text(.055,y,["sherpa-onnx","Windows System.Speech"][i],color=colors[i],weight="bold",size=11)
        fig.text(.395,y,f"{s['misses']} misses in {s['positives']} positives",size=11,color=ink)
        fig.text(.65,y,f"{s['false_activations']} false stops in {s['clips']-s['positives']} negatives",size=11,color=ink)
    fig.text(.055,.117,"Timed detections  •  milliseconds after phrase end",size=11,weight="bold",color=ink)
    for i,s in enumerate(summaries):
        hits = [f"{t['latency_ms']:,.0f}" for t in reports[i]["trials"] if t["latency_ms"] is not None]
        label = "   /   ".join(hits[:6]) + ("   …" if len(hits)>6 else "")
        fig.text(.055,.074-.04*i,label or "None",size=11,color=colors[i])
    destination.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(destination,dpi=150)
    plt.close(fig)
    print(destination.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    plot(args.folder,args.out or args.folder/"benchmark.png")
