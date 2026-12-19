# Motion sources and data split

Licence: mozi_rl code is GPL-3.0, but its `THIRD_PARTY_NOTICES.md` states that the sample motions, the retargeted trajectories and training exports come from public datasets or the internet, are for learning, research and technical demonstration only, and are **not** covered by GPLv3. The checkpoints in this hand-off inherit that restriction. The bundled motions are already retargeted for moziv1.0; this work re-exports them for moziv1.1 (see train_manifest.json).

| clip | split | raw source (mozi_rl@db66e77/tools/sample_motion) | format / backend | raw -> target fps | playback speed | raw clip (s) | frames @ 50 Hz | moziv1.1 npz SHA256 |
|---|---|---|---|---|---|---|---|---|
| freestyle_dance | train | `freestyle_dance.bvh` | bvh | - -> 50.0 Hz | 0.85 | 13.50 | 971 | `8a70ba11ad2a44329c798c8d418c514c706c072f580d93bdc7b4a4af98d0ab36` |
| gouxiong_duosuomao | train | `gouxiong_duosuomao.mp4` | gvhmr | 60.0 -> 50.0 Hz | 0.85 | 4.43 | 501 | `3f70bf49d130bf354c4d0d381cde3c3e2a8476faf8d1a338b75e6af0376a20ce` |
| hiphop_dance | train | `hiphop_dance.pkl` | aist_pkl | - -> 50.0 Hz | 0.78 | 11.98 | 965 | `83251e186edd004fb941cddc1ba3728371298022f2e9732652aa983027c352f1` |
| jazz_dance | train | `jazz_dance.pkl` | aist_pkl | - -> 50.0 Hz | 0.78 | 8.72 | 756 | `cc80391805f5d50a9ff02f4eb8fa695e8b93ae159bd4c519bb8ae13477fbefbb` |
| langzi_tiqiu | train | `langzi_tiqiu.mp4` | gvhmr | 60.0 -> 50.0 Hz | 0.85 | 4.83 | 461 | `6a70e0efcf7752ea26f19a034c708270c29760991241e05e05bd1565cdb8db51` |
| popping_dance | train | `popping_dance.mp4` | gvhmr | 59.94 -> 50.0 Hz | 0.78 | 10.64 | 879 | `b826bfe417461ab40ff463693ef741a2f65b171f3fd9b5038af8fe3d77b3944c` |
| shanshenbu | train | `shanshenbu.mp4` | gvhmr | 60.0 -> 50.0 Hz | 0.75 | 6.83 | 633 | `83fb85ff3cda3a463bc10b045bfa20622308416e3b2f376626ec042adfed907d` |
| waacking_dance | train | `waacking_dance.pkl` | aist_pkl | - -> 50.0 Hz | 0.78 | 7.98 | 689 | `2f363977fb38a30f4412971fe8a75fa9c761619649f4f5bfd15ee02ec7965cfc` |
| yaotouhuangnao | train | `yaotou_huangnao.mp4` | gvhmr | 60.0 -> 50.0 Hz | 0.85 | 3.77 | 399 | `fd588124adb4f92a8220ce734e9c4b543a60cb1def4205675d5d6b2ffaf04425` |
| tiktok | unseen | `TikTok.mp4` | gvhmr | 60.0 -> 50.0 Hz | 0.82 | 17.93 | 1654 | `af6336daa2553e400de827a38cb4b1011f64852fa3aa13585ca6e89b79bc6b25` |
| tieshankao | unseen | `tieshankao.mp4` | gvhmr | 30.0 -> 50.0 Hz | 0.7 | 1.57 | 811 | `99092ad1ad0a4ba9e783c283eced7ffaaf3b28b9dc34a307ea353cae8c8caf88` |

Unseen clips (tiktok, tieshankao) were never trained on and never used to choose a checkpoint or an iteration count.
