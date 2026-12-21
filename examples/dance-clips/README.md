# Dance review clips

These seven silent inputs reproduce the [recorded review checks](../../docs/validation.md#dance-clip-checks). They are not approved animations or ground truth. For a first run try **Pas de bourrée**. Use **Boogie woogie** to inspect a crossing. The last three clips demonstrate when to stop rather than invent missing joints.

## Attribution and individual licenses

Each MP4 is an excerpt of the linked work. Source links point to the Wikimedia Commons file descriptions reviewed for this release. MOV2RIG contributors trimmed the recordings, removed audio, scaled the image to 848 pixels wide, converted to 25 fps and encoded H.264 MP4. Each adaptation is offered under the same license as its source, **not MIT**. Start and length are FFmpeg input arguments in seconds; the frame count is the decoded result.

| Excerpt | Original title and source | Creator | License | Start / length | Frames | Count hint |
| --- | --- | --- | --- | --- | ---: | ---: |
| [boogie-woogie.mp4](boogie-woogie.mp4) | [Boogie woogie](https://commons.wikimedia.org/w/index.php?oldid=828528706) · [original upload](https://www.youtube.com/watch?v=uH6-MfpbwCc) | SwingNellia | [CC BY 3.0][by] | 1 / 6 | 150 | 2 |
| [balance.mp4](balance.mp4) | [Balancé, ballet technique tutorial](https://commons.wikimedia.org/w/index.php?oldid=815614251) | Tcshaw427 | [CC BY-SA 3.0][sa3] | 3.8 / 3.7 | 93 | 1 |
| [pas-de-bourree.mp4](pas-de-bourree.mp4) | [Pas de bourree, ballet technique tutorial](https://commons.wikimedia.org/w/index.php?oldid=470628515) | Tcshaw427 | [CC BY-SA 3.0][sa3] | 3.8 / 3.7 | 93 | 1 |
| [plie.mp4](plie.mp4) | [Plié, ballet technique tutorial](https://commons.wikimedia.org/w/index.php?oldid=718481759) | Tcshaw427 | [CC BY-SA 3.0][sa3] | 3.8 / 3.7 | 93 | 1 |
| [tendu.mp4](tendu.mp4) | [Tendu, ballet technique tutorial](https://commons.wikimedia.org/w/index.php?oldid=500063009) | Tcshaw427 | [CC BY-SA 3.0][sa3] | 3.8 / 6 | 150 | 1 |
| [swing-dance.mp4](swing-dance.mp4) | [Swing Dance](https://commons.wikimedia.org/w/index.php?oldid=1096393878) · [original upload](https://www.youtube.com/watch?v=2ix_RkWqkGY) | vincefry100 | [CC BY 3.0][by] | 1 / 6 | 150 | 2 |
| [toronto-swing.mp4](toronto-swing.mp4) | [Swing dance in Toronto in November 2023 video](https://commons.wikimedia.org/w/index.php?oldid=822091671) | Sdkb | [CC BY-SA 4.0][sa4] | 1 / 6 | 150 | 2 |

[by]: https://creativecommons.org/licenses/by/3.0/
[sa3]: https://creativecommons.org/licenses/by-sa/3.0/
[sa4]: https://creativecommons.org/licenses/by-sa/4.0/

The Toronto copy also omits location metadata. Its decoded frames and timestamps match the test input, but its file hash differs. Start a fresh job rather than reusing a capture bound to an earlier copy.

When sharing a clip, keep its title, creator, source, license link and modification notice with it. Describe any further changes. Share adaptations of BY-SA material under the applicable ShareAlike terms. Do not imply endorsement or add restrictions that prevent licensed reuse. No performer releases or separate publicity permissions are supplied. Check the intended use, especially advertising. The original soundtracks, model weights, review sheets and robot renders are not part of this collection.

## Reproduce a review

Follow the [setup instructions](../../README.md#quick-start) and work outside the checkout. Set `S` to the checkout and `POSE_MODEL` to the local MediaPipe wheel. Choose fresh output directories.

```bash
python "$S/scripts/run.py" "$S/examples/dance-clips/boogie-woogie.mp4" pair \
  --model "$POSE_MODEL" --count 2 --agent --format qa
python "$S/scripts/review.py" pair --packet --limit 12 --out pair-sheets
```

Open `pair-sheets/index.json` and compare both performers across the turn. Check the source around frame 95 as well as the sampled frames. Keep review outputs private. For an existing retargeted example, see the [separately licensed hip-hop pack](../hiphop-dance/README.md).
