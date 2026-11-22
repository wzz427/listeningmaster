# 切割质量报告 · 250130

引擎 slicing/1.1.0（SPEC-012）。低于线先查讲稿和录音是不是同一版，再查机器耳朵有没有被限流。

- **对上率**：964/1156（83%）——红线 80%
- **首末词通过率**（机器耳朵）：正文 96 句，第一个词听到的 86/96（90%）、最后一个词听到的 86/96（90%）
- **边界挪动**：精修句首中位 -80 毫秒（最远 170）、句末中位 -60 毫秒（最远 110）——超过 200 毫秒查精修搜索范围；机器耳朵另挪 73 处（上限 600 毫秒）
- **疑点句**（要人耳抽查）：机器挪到头也没听到的 11 处、照人耳确认改的 0 处、照人定说话人改的 0 处
- 机器耳朵缓存：新听 0 段、现成 272 段
  - 第 1 句开头「Minute English from BBC Learning English…」，机器听到「english from bbc learning english dot co」
  - 第 7 句结尾「I've been playing my guitar since I was …」，机器听到「i've been playing my guitar since i was 」
  - 第 23 句结尾「Well, I’ll reveal the answer at the end …」，机器听到「well i'll reveal the answer at the end o」
  - 第 42 句结尾「So I learnt my first proper song on guit…」，机器听到「so i learned my first proper song on gui」
  - 第 51 句结尾「So I owe a lot to busking.」，机器听到「so i owe a lot to baskin」
  - 第 65 句开头「Cause I always like the cold.」，机器听到「'cause i always like the cold」
  - 第 66 句结尾「I need something belong in a song.」，机器听到「i need to be loved and someone」
  - 第 72 句开头「Pippa?」，机器听到「paper」
  - 第 72 句结尾「Pippa?」，机器听到「paper」
  - 第 75 句结尾「He's had 21 number one songs and The Bea…」，机器听到「had twenty one number one songs and the 」
  - 第 80 句开头「bunch of people is group of people.」，机器听到「a bunch of people is a group of people」

（这页是汇总；细账在 align_report.md、bounds_report.md、ear_report.md。）
