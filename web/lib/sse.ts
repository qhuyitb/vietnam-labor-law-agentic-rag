// Bộ đọc Server-Sent Events theo từng mẩu: fetch trả body từng đoạn, một sự kiện có thể bị cắt
// giữa hai đoạn nên phải giữ phần dư. Theo đặc tả WHATWG: dòng trống kết thúc một sự kiện, nhiều
// dòng `data:` nối bằng "\n", dòng bắt đầu bằng ":" là chú thích (sse-starlette dùng cho ping).

export interface SseMessage {
  event: string;
  data: string;
}

export class SseParser {
  private buffer = "";
  private event = "";
  private data: string[] = [];

  // Nhận một đoạn chữ, trả các sự kiện đã đủ
  push(chunk: string): SseMessage[] {
    let text = this.buffer + chunk;
    // "\r\n" bị cắt giữa hai đoạn: giữ "\r" lại, không thì "\n" ở đoạn sau thành một dòng trống thừa
    const hold = text.endsWith("\r") ? "\r" : "";
    if (hold) text = text.slice(0, -1);
    const out: SseMessage[] = [];
    const lines = text.split(/\r\n|\r|\n/);
    // Dòng cuối có thể chưa trọn, giữ lại chờ đoạn sau
    this.buffer = (lines.pop() ?? "") + hold;
    for (const line of lines) {
      const message = this.line(line);
      if (message) out.push(message);
    }
    return out;
  }

  // Gọi khi stream đóng: sự kiện cuối không có dòng trống đi sau vẫn được trả
  flush(): SseMessage[] {
    const out: SseMessage[] = [];
    const rest = this.buffer.replace(/\r$/, "");
    if (rest) {
      const message = this.line(rest);
      if (message) out.push(message);
      this.buffer = "";
    }
    const last = this.line("");
    if (last) out.push(last);
    return out;
  }

  private line(line: string): SseMessage | null {
    if (line === "") {
      if (this.data.length === 0) {
        this.event = "";
        return null;
      }
      const message = { event: this.event || "message", data: this.data.join("\n") };
      this.event = "";
      this.data = [];
      return message;
    }
    if (line.startsWith(":")) return null;
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    let value = colon === -1 ? "" : line.slice(colon + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") this.event = value;
    else if (field === "data") this.data.push(value);
    return null;
  }
}
