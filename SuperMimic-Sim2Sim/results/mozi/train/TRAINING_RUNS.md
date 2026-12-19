# Every full training run (MuJoCo)

| job tag | motion | iterations | seed | stress gate | failing scenarios | nominal joint MAE (rad) | held-out seeds 13/13 | robust | policy.onnx SHA256 |
|---|---|---|---|---|---|---|---|---|---|
| single | hiphop_dance | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0427 | - | no | `9e4b705279bbec0d18788a52f7c6df3661840ca8cb02ea2d3cd71e37e21525ca` |
| queue1 | train_v11_9 | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0461 | - | no | `a074d50ca9d6dbeb38092feeab1958893c0b445df1906294e04c2e8a311f509e` |
| queue2 | hiphop_dance | 8000 | 42 | 13/13 | - | 0.0451 | 5/5 | yes | `5e5ec1e58bf5cac7b5d928f51a5a03ec9f65af021003ac7d8eb1433ea60a7cf6` |
| queue3 | hiphop_dance | 5000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0500 | - | no | `839adb367f77eeef952a55f49af896d625dfd35c762299f3e8b82f8582bfca85` |
| queue4 | jazz_dance | 10000 | 42 | 11/13 | S3d_real_combo_tilt, S3e_real_hip_splay | 0.0307 | - | no | `de0f4cf759e0520f92ba055dc4f6489246fd4ad0f90e4ce8bd2bf69e44dd44de` |
| freestyle_dance_10000 | freestyle_dance | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0457 | - | no | `73645f52182355a4efb4e8cf0f5bdd3954b118f9feb5f95c5b024c24795360c9` |
| waacking_dance_10000 | waacking_dance | 10000 | 42 | 13/13 | - | 0.0356 | 5/5 | yes | `8aab44febc262f5035ae437a2aa74c247eebee97c570dba9e3699570115a4aeb` |
| popping_dance_10000 | popping_dance | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0404 | - | no | `50f2b94e32cfc6d796b59b87cbd8c8b8c59d0cd795d6523a64f27e89de35f3d3` |
| gouxiong_duosuomao_10000 | gouxiong_duosuomao | 10000 | 42 | 13/13 | - | 0.0476 | 5/5 | yes | `9927dcff18576514092b6cbdbcdb1d0451959c792245b2903e330781ce8e1830` |
| langzi_tiqiu_10000 | langzi_tiqiu | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0494 | - | no | `c3bd38338aa066827a603def65a7d7702030de6cd62bf46ed47d8a95ab1c9ac5` |
| shanshenbu_10000 | shanshenbu | 10000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0392 | - | no | `63f6f902b42fbcd6b8b0fae88d0e87061252c75431b2ee4acc3d56bdbddd1cfa` |
| yaotouhuangnao_10000 | yaotouhuangnao | 10000 | 42 | 13/13 | - | 0.0447 | 5/5 | yes | `999b27d2edb2ffe9def3a70420fabe207718556062075c402222e02ca7ac9b3c` |
| train_v11_9_9000 | train_v11_9 | 9000 | 42 | 12/13 | S3d_real_combo_tilt | 0.0594 | - | no | `7c5bd08f0e033b8d5ccd2f236209535c24652bb7d913b1c6d7b8ce75133f4104` |
| jazz_dance_8000 | jazz_dance | 8000 | 42 | 13/13 | - | 0.0330 | 2/5 | no | `4baf4e4908b64821b5760dfd5c86c73977006c2d6a85316a27c8f99fc9e761cd` |
| freestyle_dance_9000 | freestyle_dance | 9000 | 42 | 0/13 | S1_nominal_p12_24ms, S1b_fast_p12_16ms, S2_unoq_40ms_drop12, S3_hw_mismatch_slop_lowv, S3b_real_soft_legs_com, S3c_hardfloor_inertia_tilt, S3d_real_combo_tilt, S3e_real_hip_splay, S4a_slippery_floor, S4b_sticky_floor, S5_sensor_imu_yaw, S5b_real_jvel_8p4v_yaw25, S6_coldstart_push | 0.1779 | - | no | `5b9dafee57a5386e86cc2eb7bf0d70eae049b7008628228b7dfe8cb671c30fd6` |
| popping_dance_5000 | popping_dance | 5000 | 42 | 13/13 | - | 0.0621 | 5/5 | yes | `77c751aadd1aff356326666bd96b35b32cb8b52ae05f9d7a04116e7ab490c6cb` |
| shanshenbu_9000 | shanshenbu | 9000 | 42 | 13/13 | - | 0.0401 | 5/5 | yes | `44fab7aec47f1eca1470d6674819c1108064369da62e2696d47e2222d3b19b37` |
| langzi_tiqiu_9000_seed1 | langzi_tiqiu | 9000 | 1 | 0/13 | S1_nominal_p12_24ms, S1b_fast_p12_16ms, S2_unoq_40ms_drop12, S3_hw_mismatch_slop_lowv, S3b_real_soft_legs_com, S3c_hardfloor_inertia_tilt, S3d_real_combo_tilt, S3e_real_hip_splay, S4a_slippery_floor, S4b_sticky_floor, S5_sensor_imu_yaw, S5b_real_jvel_8p4v_yaw25, S6_coldstart_push | 0.1446 | - | no | `f49def520fb6dfbf5376545d2edee1decb51f20b9bc4f49cc010b3a7ef1be27d` |
| langzi_tiqiu_8000_seed1 | langzi_tiqiu | 8000 | 1 | 12/13 | S3d_real_combo_tilt | 0.0500 | - | no | `3337d570ac2c29dcb0cdc2b9351caf39c976ddb8c276d0b086f192065cdf17a6` |
| freestyle_dance_10000_seed1 | freestyle_dance | 10000 | 1 | 0/13 | S1_nominal_p12_24ms, S1b_fast_p12_16ms, S2_unoq_40ms_drop12, S3_hw_mismatch_slop_lowv, S3b_real_soft_legs_com, S3c_hardfloor_inertia_tilt, S3d_real_combo_tilt, S3e_real_hip_splay, S4a_slippery_floor, S4b_sticky_floor, S5_sensor_imu_yaw, S5b_real_jvel_8p4v_yaw25, S6_coldstart_push | 0.2143 | - | no | `556251e4352da9e8e01ca351c1e7e123d26842c29808b75d3e6f6570607c5cbc` |
| freestyle_dance_10000_seed2 | freestyle_dance | 10000 | 2 | 13/13 | - | 0.0453 | 2/5 | no | `e8479dd23f225d1e3a9265295425e33e8d79562b7bea61da85f92b686a687af2` |
| jazz_dance_8000_seed1 | jazz_dance | 8000 | 1 | 12/13 | S3d_real_combo_tilt | 0.0354 | - | no | `1a6e719251389ec47ec13fb640282583d9fc0d2fb2b1929a035116034bd9a0de` |
| hiphop_dance_8000_seed1 | hiphop_dance | 8000 | 1 | 13/13 | - | 0.0448 | 5/5 | yes | `eb78cd89407ba74153f47b5d19c318722f84694ac67c9c1e8325a04d3caec1ee` |
| hiphop_dance_8000_seed2 | hiphop_dance | 8000 | 2 | 13/13 | - | 0.0456 | 5/5 | yes | `af04f359177f7918924358c3e974a78ecfba50722adf7ce2d97a65ecf781ab34` |
| train_v11_9_9000_seed1 | train_v11_9 | 9000 | 1 | 12/13 | S3d_real_combo_tilt | 0.0671 | - | no | `91dd17b83dbc919bae25a3768b7fc5840450f545fbd5b99c06ee12e42da247ad` |
| train_v11_9_20000 | train_v11_9 | 20000 | 42 | 11/13 | S3d_real_combo_tilt, S3e_real_hip_splay | 0.0413 | - | no | `fcbc424056ff811068684b1c37014d6ab61c08f53e4bc44526cacdc027c1e6d8` |
| langzi_tiqiu_10000_seed2 | langzi_tiqiu | 10000 | 2 | 13/13 | - | 0.0423 | 5/5 | yes | `8988f609f92729841738ab6622e10ed60cc198bcaabc1ac7ff8dd168ec039771` |
| train_v11_9_17000_seed2saveinterval500 | train_v11_9 | 17000 | 2 | 12/13 | S3d_real_combo_tilt | 0.0503 | - | no | `8ad8b2a104d2fcf30e4bd4b1c58e2e94c9dfc60af9f5d7e0c544caec3c5591aa` |
| train_v11_9_10000_seed2 | train_v11_9 | 10000 | 2 | 12/13 | S5_sensor_imu_yaw | 0.0497 | - | no | `19f50e40f279df1817a35df009e0727ff8fd87ed5f902b0528f2d646b7dc7f50` |
| train_v11_9_17000_seed3saveinterval500 | train_v11_9 | 17000 | 3 | 13/13 | - | 0.0424 | 5/5 | yes | `cae011a7bfc0fb124842e35354a119d61aa05673b3663bf65c18acb5aea894fb` |
| train_v11_9_10000_seed3 | train_v11_9 | 10000 | 3 | 13/13 | - | 0.0534 | 5/5 | yes | `04b7505451a7ce09c8135aeb3163d0dfb5ab3c3e7dd2d6b7a7dd5a1a061ae84e` |
| jazz_dance_8000_seed2 | jazz_dance | 8000 | 2 | 13/13 | - | 0.0300 | 5/5 | yes | `2bf5478b03e1fe746397931339b2958919534cd67361463b6121e8727a992edc` |
| train_v11_9_17000_seed4saveinterval500 | train_v11_9 | 17000 | 4 | 13/13 | - | 0.0434 | 5/5 | yes | `a72d3d088e6a06745e892eac3b3f2197f98d5908ffb03e766b27b3eedffe64b0` |
| freestyle_dance_10000_seed3 | freestyle_dance | 10000 | 3 | 12/13 | S3d_real_combo_tilt | 0.0438 | - | no | `579341f418837ae7306529d7ba07371d2044a8a9333de8326e47924ab4a6ec42` |
| train_v11_9_10000_seed4 | train_v11_9 | 10000 | 4 | 11/13 | S3d_real_combo_tilt, S3e_real_hip_splay | 0.0471 | - | no | `342b66f45eb06fe588e40315477fcbc5fced91e61a486c17f9248c015c3d4b13` |
| freestyle_dance_10000_seed4saveinterval500 | freestyle_dance | 10000 | 4 | 13/13 | - | 0.0384 | 5/5 | yes | `f51b31e4253aa4ac45db016fede194d8cb933e268050324f4893a4925b8a49a9` |
| freestyle_dance_10000_seed3saveinterval500 | freestyle_dance | 10000 | 3 | 12/13 | S3d_real_combo_tilt | 0.0436 | - | no | `a214601219834f92b782173cbba98e8a906c3bc642459245c3462605735cf4c4` |
| jazz_dance_8000_seed3 | jazz_dance | 8000 | 3 | 13/13 | - | 0.0323 | 5/5 | yes | `1cf57d93e8ce8b858a417a53294be9b080cd661a4365420167020e373d569b88` |
| waacking_dance_10000_seed1 | waacking_dance | 10000 | 1 | 13/13 | - | 0.0388 | 5/5 | yes | `57ec25d4cb6cd38636abe5225e396fdbeb1033c7b18d211eab81fe1e1e87ab68` |
| gouxiong_duosuomao_10000_seed1 | gouxiong_duosuomao | 10000 | 1 | 13/13 | - | 0.0513 | 5/5 | yes | `7756d4a355de8861fb640cfc65e0aed5bdd6b06fb7cd27d506d1c5229b4dfea3` |
| yaotouhuangnao_10000_seed1 | yaotouhuangnao | 10000 | 1 | 13/13 | - | 0.0411 | 2/5 | no | `ee250bab17f114f6640c8cd8b68aabed7c17338fb319a648f1bf9ea8e748da2e` |
| popping_dance_5000_seed1 | popping_dance | 5000 | 1 | 13/13 | - | 0.0467 | 5/5 | yes | `8e9407a5d9c2e0cbe75404c598b14c9e99d46237e740f8dc2ab1d62be9197e7b` |
| shanshenbu_9000_seed1 | shanshenbu | 9000 | 1 | 13/13 | - | 0.0409 | 5/5 | yes | `b20305ff41b7efa025fb936231ba278908f70b22f0a12f0646c0bea03764f7ef` |
| langzi_tiqiu_10000_seed3 | langzi_tiqiu | 10000 | 3 | 12/13 | S3d_real_combo_tilt | 0.0473 | - | no | `999c062f459b6fb323d5b4e11875fe9c0d34962b24f6db65a8c8aa6580fb8d5f` |
| train_v11_9_17000_seed8saveinterval500 | train_v11_9 | 17000 | 8 | 13/13 | - | 0.0442 | 5/5 | yes | `8a5f4580ad9cfc9922a685b5d8f3d31c261dcf3bd8c127c51d4b0bf015befabb` |
| freestyle_dance_10000_seed5saveinterval500 | freestyle_dance | 10000 | 5 | 13/13 | - | 0.0467 | 2/5 | no | `36e5e738400ff6576a8a38a19be48c0b3491fe07cd9f9ef4ba217fc3acdbef8a` |
| yaotouhuangnao_10000_seed2 | yaotouhuangnao | 10000 | 2 | 13/13 | - | 0.0398 | 5/5 | yes | `46366fa121aff558137c1e56b5029ce2b34f7de782ea85294e9b87c1334f9603` |
| langzi_tiqiu_10000_seed4 | langzi_tiqiu | 10000 | 4 | 13/13 | - | 0.0493 | 3/5 | no | `36e35691bac48fe0b761fe210b8a138dbc242ce16f9e3177038ac6e655eb2f00` |
| freestyle_dance_10000_seed6saveinterval500 | freestyle_dance | 10000 | 6 | 12/13 | S3d_real_combo_tilt | 0.0457 | - | no | `b0ce4408332e8afb69d9a3c6c46596776d84c4ae5790694136b76b088d1bf4e9` |
| langzi_tiqiu_10000_seed5 | langzi_tiqiu | 10000 | 5 | 13/13 | - | 0.0400 | 2/5 | no | `10917823228c3475cd8cae6453dea3de7ce6331ec5dc8191200511c5a8e0a45e` |
