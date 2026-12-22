import L from "leaflet";
import { severityColor } from "./risk";
import type { Heatmap } from "./types";

const PIXEL = 6; // Each computed sample covers 6 screen pixels; the browser smooths the rest.
const PADDING = 0.25; // Extra area drawn around the view, so panning shows no blank edge.
const SHADES = 256;

const palette = Array.from({ length: SHADES }, (_, i) => severityColor((i / (SHADES - 1)) * 4));

/**
 * Weather severity around the routes, for any fractional hour.
 *
 * Forecast cells sit on a regular grid, so every sample is a bilinear blend of at most four of
 * them. All hours are already in memory, so moving the slider only repaints a small canvas.
 */
export class HeatmapLayer extends L.Layer {
  private canvas = L.DomUtil.create("canvas", "heatmap-canvas leaflet-zoom-hide");
  private buffer = document.createElement("canvas");
  private hour = 0;
  private grid: Int32Array;
  private rows: { min: number; count: number };
  private cols: { min: number; count: number };

  constructor(private data: Heatmap) {
    super({ pane: "heatmap" });
    const extent = (values: number[]) => {
      const min = values.reduce((a, b) => Math.min(a, b));
      return { min, count: values.reduce((a, b) => Math.max(a, b)) - min + 1 };
    };
    this.rows = extent(data.cells.map((c) => c.i));
    this.cols = extent(data.cells.map((c) => c.j));
    this.grid = new Int32Array(this.rows.count * this.cols.count).fill(-1);
    data.cells.forEach((c, index) => {
      this.grid[(c.i - this.rows.min) * this.cols.count + c.j - this.cols.min] = index;
    });
  }

  onAdd(map: L.Map): this {
    this.getPane()!.appendChild(this.canvas);
    map.on("moveend resize", this.draw, this);
    this.draw();
    return this;
  }

  onRemove(map: L.Map): this {
    map.off("moveend resize", this.draw, this);
    this.canvas.remove();
    return this;
  }

  setHour(hour: number) {
    this.hour = Math.max(0, Math.min(this.data.hours, hour));
    if (this._map) this.draw();
  }

  private draw() {
    const map = this._map;
    const size = map.getSize();
    if (!size.x || !size.y) return;
    const origin = L.point(-size.x * PADDING, -size.y * PADDING).round();
    const width = Math.ceil((size.x * (1 + 2 * PADDING)) / PIXEL);
    const height = Math.ceil((size.y * (1 + 2 * PADDING)) / PIXEL);
    this.buffer.width = width;
    this.buffer.height = height;
    const context = this.buffer.getContext("2d")!;
    const image = context.createImageData(width, height);

    const { step, cells, hours } = this.data;
    const early = Math.floor(this.hour);
    const late = Math.min(hours, early + 1);
    const blend = this.hour - early;
    const values = Float32Array.from(cells, (c) => c.severity[early] * (1 - blend) + c.severity[late] * blend);

    // In web Mercator, longitude depends only on x and latitude only on y.
    const at = (x: number, y: number) => map.containerPointToLatLng([origin.x + (x + 0.5) * PIXEL, origin.y + (y + 0.5) * PIXEL]);
    const columns = Float64Array.from({ length: width }, (_, x) => at(x, 0).lng / step - this.cols.min);

    for (let y = 0; y < height; y++) {
      const row = at(0, y).lat / step - this.rows.min;
      const i = Math.floor(row);
      if (i < -1 || i >= this.rows.count) continue;
      for (let x = 0; x < width; x++) {
        const column = columns[x];
        const j = Math.floor(column);
        if (j < -1 || j >= this.cols.count) continue;
        let total = 0;
        let coverage = 0;
        for (let corner = 0; corner < 4; corner++) {
          const ci = i + (corner >> 1);
          const cj = j + (corner & 1);
          if (ci < 0 || cj < 0 || ci >= this.rows.count || cj >= this.cols.count) continue;
          const index = this.grid[ci * this.cols.count + cj];
          if (index < 0) continue;
          const weight = (1 - Math.abs(row - ci)) * (1 - Math.abs(column - cj));
          total += values[index] * weight;
          coverage += weight;
        }
        if (coverage < 0.02) continue;
        const [r, g, b, alpha] = palette[Math.round(((total / coverage) * (SHADES - 1)) / 4)];
        const offset = (y * width + x) * 4;
        image.data[offset] = r;
        image.data[offset + 1] = g;
        image.data[offset + 2] = b;
        image.data[offset + 3] = alpha * Math.min(1, coverage * 1.4) * 255; // fades at the corridor edge
      }
    }
    context.putImageData(image, 0, 0);

    this.canvas.width = width * PIXEL;
    this.canvas.height = height * PIXEL;
    const target = this.canvas.getContext("2d")!;
    target.imageSmoothingQuality = "high";
    target.drawImage(this.buffer, 0, 0, this.canvas.width, this.canvas.height);
    L.DomUtil.setPosition(this.canvas, map.containerPointToLayerPoint(origin));
  }
}
