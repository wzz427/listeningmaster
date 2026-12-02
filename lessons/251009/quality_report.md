# 切割质量报告 · 251009

引擎 slicing/1.1.1（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：930/1063（87%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 67 句，第一个词听到的 61/67（91%）、最后一个词听到的 63/67（94%）
- **边界挪动**：精修句首中位 -70 毫秒（最远 140）、句末中位 -60 毫秒（最远 110）——超过 200 毫秒查精修搜索范围；机器耳朵另挪 43 处（上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 3 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 14 段、现成 140 段
  - 第 34 句结尾「Well, I'll reveal the correct answer lat…」，机器听到「i'll reveal the correct answer later in 」
  - 第 44 句开头「MyPolis mirrors the political activities…」，机器听到「my polis mirrors the political activitie」
  - 第 67 句结尾「Once again, our six minutes are up, but …」，机器听到「once again our six minutes are up but re」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
