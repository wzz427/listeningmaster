# 切割质量报告 · 261009

引擎 slicing/1.2.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：1059/1072（99%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 77 句，第一个词听到的 72/77（94%）、最后一个词听到的 75/77（97%）
- **边界挪动**：句首中位 -50 毫秒（最远 140 毫秒）、句末中位 -60 毫秒（最远 110 毫秒）。机器耳朵另挪 58 处（试探距离上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 4 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 36 段、现成 105 段
  - 第 9 句开头「Uh, Now I told you I watched a film last…」，机器听到「now i told you i watched a film last nig」
  - 第 23 句开头「Um, I can't remember what film, but it w…」，机器听到「i can't remember what film but it was a 」
  - 第 23 句结尾「Um, I can't remember what film, but it w…」，机器听到「i can't remember what film but it was a 」
  - 第 62 句结尾「I wouldn't go to the cinema to watch a r…」，机器听到「i wouldn't go to the cinema to watch a r」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
