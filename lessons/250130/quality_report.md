# 切割质量报告 · 250130

引擎 slicing/1.2.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：974/1017（96%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 88 句，第一个词听到的 80/88（91%）、最后一个词听到的 78/88（89%）
- **边界挪动**：句首中位 -80 毫秒（最远 170 毫秒）、句末中位 -60 毫秒（最远 110 毫秒）。机器耳朵另挪 67 处（试探距离上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 9 处、照人耳确认改的 0 处、照人定说话人改的 1 处
- 机器耳朵缓存：新听 1 段、现成 272 段
  - 第 6 句结尾「I've been playing my guitar since I was …」，机器听到「i've been playing my guitar since i was 」
  - 第 22 句结尾「Well, I’ll reveal the answer at the end …」，机器听到「well i'll reveal the answer at the end o」
  - 第 41 句结尾「So I learnt my first proper song on guit…」，机器听到「so i learned my first proper song on gui」
  - 第 50 句结尾「So I owe a lot to busking.」，机器听到「so i owe a lot to baskin」
  - 第 64 句开头「Cause I always like the cold.」，机器听到「'cause i always like the cold」
  - 第 65 句结尾「I need something belong in a song.」，机器听到「i need to be loved and someone」
  - 第 70 句开头「Pippa?」，机器听到「paper」
  - 第 70 句结尾「Pippa?」，机器听到「paper」
  - 第 73 句结尾「He's had 21 number one songs and The Bea…」，机器听到「had twenty one number one songs and the 」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
