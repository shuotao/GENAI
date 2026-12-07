"""session.py vtt_to_srt():Teams/Stream 文字記錄 VTT → SRT(確定性,原則 6)。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from session import vtt_to_srt  # noqa: E402

TEAMS_VTT = """WEBVTT

83e727d0-f6d6-44b5-af6f-09088fbd0d55/172-0
00:00:20.524 --> 00:00:22.244
好，各位軟體都已經打開了嗎？

83e727d0-f6d6-44b5-af6f-09088fbd0d55/218-0
00:00:51.924 --> 00:01:06.634
<v 講師>好，那我們先來看一下那個教材的部分，</v>
基本上我們的第一天會是講建築結構。

NOTE 這是註解

d0726c77/11492-0
03:51:09.122 --> 03:51:13.042 align:start
那我們今天課就到這邊囉。
"""


class VttToSrt(unittest.TestCase):
    def test_teams_vtt(self):
        srt = vtt_to_srt(TEAMS_VTT)
        blocks = srt.strip().split("\n\n")
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0].splitlines(),
                         ["1", "00:00:20,524 --> 00:00:22,244", "好，各位軟體都已經打開了嗎？"])
        # 多行合併、去 <v> 標籤
        self.assertEqual(blocks[1].splitlines()[2],
                         "好，那我們先來看一下那個教材的部分， 基本上我們的第一天會是講建築結構。")
        # cue settings 丟棄、NOTE 略過
        self.assertEqual(blocks[2].splitlines()[1], "03:51:09,122 --> 03:51:13,042")

    def test_short_timestamp_gets_hours(self):
        srt = vtt_to_srt("WEBVTT\n\n01:02.500 --> 01:03.000\n嗨\n")
        self.assertIn("00:01:02,500 --> 00:01:03,000", srt)


if __name__ == "__main__":
    unittest.main()
