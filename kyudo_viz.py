import math
import plotly.graph_objects as go

def create_muscle_radar_chart(muscle_scores: dict):
    _short_labels = {
        "首肩の脱力(僧帽筋)": "首肩の脱力<br>(僧帽筋)",
        "背中の引き込み(広背筋)": "背中の引き込み<br>(広背筋)",
        "胸郭の広がり(深呼吸)": "胸郭の広がり<br>(深呼吸)",
        "体幹・丹田の安定": "体幹・丹田<br>の安定",
        "手の内の柔らかさ": "手の内の<br>柔らかさ",
        "十文字の伸び合い": "十文字の<br>伸び合い",
    }
    categories = [_short_labels.get(str(k), str(k)) for k in muscle_scores.keys()]
    values = [max(0.0, min(100.0, float(v))) for v in muscle_scores.values()]

    # レーダーチャートを閉じるために先頭要素を末尾に追加
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]

    benchmark_values = [85] * len(categories_closed)
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=benchmark_values,
        theta=categories_closed,
        fill='none',
        line=dict(color='rgba(16, 185, 129, 0.78)', width=2, dash='dash'),
        name='熟練者EMG研究基準（目安85）'
    ))
    fig.add_trace(go.Scatterpolar(
        r=values_closed,
        theta=categories_closed,
        fill='toself',
        fillcolor='rgba(91, 132, 196, 0.22)',
        line=dict(color='#5b84c4', width=2.5),
        marker=dict(size=6, color='#5b84c4'),
        name='今回の推定筋活動バランス'
    ))

    fig.update_layout(
        dragmode=False,
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                autorange=False,
                tickvals=[20, 40, 60, 80, 100],
                tickfont=dict(size=10, color='rgba(120,113,108,0.95)'),
                gridcolor='rgba(120,113,108,0.25)',
                linecolor='rgba(120,113,108,0.25)'
            ),
            angularaxis=dict(
                rotation=90,
                direction='clockwise',
                tickfont=dict(size=10.5, color='rgba(120,113,108,1)'),
                gridcolor='rgba(120,113,108,0.25)',
                linecolor='rgba(120,113,108,0.25)'
            ),
            bgcolor='rgba(0,0,0,0)'
        ),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=68, r=68, t=58, b=38),
        height=370,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.08,
            xanchor="center",
            x=0.5,
            font=dict(size=11)
        )
    )
    return fig

def create_3d_kyudo_skeleton(
    posture_params: dict,
    view_mode: str = "front",
    show_ideal_reference: bool = True,
):
    # 傾きパラメータの取得（外れ値で骨格が破綻しないよう安全範囲にクランプ）
    tilt_pitch = max(-15.0, min(15.0, float(posture_params.get("trunk_tilt_pitch", 0.0) or 0.0)))
    tilt_roll = max(-15.0, min(15.0, float(posture_params.get("trunk_tilt_roll", 0.0) or 0.0)))
    elbow_offset = max(-0.18, min(0.18, float(posture_params.get("shoulder_draw_level", 0.0) or 0.0) * 0.02))

    # 人によって骨格・身長・肩幅・腕の長さが違うため体格パラメータを反映
    height_scale = max(0.80, min(1.25, float(posture_params.get("height_scale", 1.0) or 1.0)))
    shoulder_width_scale = max(0.80, min(1.25, float(posture_params.get("shoulder_width_scale", 1.0) or 1.0)))
    arm_scale = max(0.80, min(1.25, 1.0 + float(posture_params.get("draw_length_ratio", 0.0) or 0.0) * 0.003))

    # 上からの視点（俯瞰）で重要になる前後ズレのパラメータ
    torikake_depth = max(-0.20, min(0.20, float(posture_params.get("torikake_depth", 0.0) or 0.0) * 0.02))
    elbow_back_depth = max(-0.20, min(0.20, float(posture_params.get("elbow_back_depth", 0.0) or 0.0) * 0.02))
    oshide_angle_y = max(-0.20, min(0.20, float(posture_params.get("oshide_angle_y", 0.0) or 0.0) * 0.02))

    # -----------------------------------------------------------
    # 3Dキーポイント座標系: x=左右(+右), y=前後(-が射手の前面/的方向), z=天地
    # カメラは y マイナス側（射手正面斜め）から見ている
    # 動画観察: 取りかけは耳〜頬の横・顔面と同じ奥行き(y≈0)
    #           妻手肘は肩の斜め後方(y≈+0.20)に張り出す
    # -----------------------------------------------------------
    kuchiwari_z = 1.56 * height_scale
    l_wrist_pos = [0.95 * arm_scale, oshide_angle_y, kuchiwari_z]
    r_wrist_pos = [-0.18 * shoulder_width_scale, torikake_depth, kuchiwari_z]

    # 口割: 矢（L_Wrist〜R_Wrist）の直線上に乗るようにx=0.0での位置を算出（zは水平維持）
    t_kw = l_wrist_pos[0] / (l_wrist_pos[0] - r_wrist_pos[0]) if (l_wrist_pos[0] - r_wrist_pos[0]) != 0 else 0.84
    kw_y = l_wrist_pos[1] + t_kw * (r_wrist_pos[1] - l_wrist_pos[1])
    kw_z = l_wrist_pos[2] + t_kw * (r_wrist_pos[2] - l_wrist_pos[2])

    # 実測MediaPipe 3Dキーポイントがある場合はそのまま実測骨格を描画（従来チャット履歴は下のテンプレートで互換維持）
    _req_joint_keys = (
        "Head", "Neck", "Chest", "Pelvis",
        "L_Shoulder", "L_Elbow", "L_Wrist",
        "R_Shoulder", "R_Elbow", "R_Wrist",
        "L_Hip", "L_Foot", "R_Hip", "R_Foot",
        "Bow_Top", "Bow_Bottom", "Kuchiwari",
    )
    _measured = posture_params.get("measured_joints_3d")
    has_measured_skeleton = isinstance(_measured, dict) and all(
        isinstance(_measured.get(jk), (list, tuple)) and len(_measured[jk]) == 3
        for jk in _req_joint_keys
    )
    if has_measured_skeleton:
        joints = {jk: [float(v) for v in _measured[jk]] for jk in _req_joint_keys}
    else:
        joints = {
            "Head": [0.0 + tilt_roll*0.01, 0.0 + tilt_pitch*0.01, 1.70 * height_scale],
            "Neck": [0.0 + tilt_roll*0.008, 0.0 + tilt_pitch*0.008, 1.50 * height_scale],
            "Chest": [0.0 + tilt_roll*0.005, 0.0 + tilt_pitch*0.005, 1.35 * height_scale],
            "Pelvis": [0.0, 0.0, 0.95 * height_scale],
            # 押手（左腕：弓を押す側・矢の高さに合わせて水平に伸ばす）
            "L_Shoulder": [0.22 * shoulder_width_scale, 0.0, 1.45 * height_scale],
            "L_Elbow": [0.58 * arm_scale, oshide_angle_y * 0.5, 1.51 * height_scale],
            "L_Wrist": l_wrist_pos,
            # 妻手（右腕：弦を引く側・会・口割と同じ高さで水平に引き込む）
            "R_Shoulder": [-0.22 * shoulder_width_scale, 0.0, 1.45 * height_scale],
            "R_Elbow": [-0.55 * arm_scale, 0.12 + elbow_back_depth, (1.47 + elbow_offset) * height_scale],
            "R_Wrist": r_wrist_pos,
            # 下半身（足踏み・胴造り）
            "L_Hip": [0.14 * shoulder_width_scale, 0.0, 0.90 * height_scale],
            "L_Foot": [0.46 * height_scale, 0.0, 0.0],
            "R_Hip": [-0.14 * shoulder_width_scale, 0.0, 0.90 * height_scale],
            "R_Foot": [-0.46 * height_scale, 0.0, 0.0],
            # 弓の上下末端（握り位置L_Wristの上が長く、下がやや短い和弓比率）
            "Bow_Top": [0.95 * arm_scale, oshide_angle_y, 2.30 * height_scale],
            "Bow_Bottom": [0.95 * arm_scale, oshide_angle_y, 0.25 * height_scale],
            # 口割: 矢が上唇〜人中に触れる基準点（矢は地面と平行）
            "Kuchiwari": [0.0, round(kw_y, 3), round(kw_z, 3)]
        }
    
    # 理想の「会」（正面：三重十文字 / 真上：第4のねらい）基準骨格の取得
    _ideal_raw = posture_params.get("ideal_joints_3d")
    has_ideal_reference = isinstance(_ideal_raw, dict) and all(
        isinstance(_ideal_raw.get(jk), (list, tuple)) and len(_ideal_raw[jk]) == 3
        for jk in _req_joint_keys
    )
    if has_ideal_reference:
        ideal_joints = {jk: [float(v) for v in _ideal_raw[jk]] for jk in _req_joint_keys}
    else:
        _hs, _sw, _am = height_scale, shoulder_width_scale, arm_scale
        _az, _ay = 1.53 * _hs, -0.10
        ideal_joints = {
            "Head": [0.0, 0.0, round(1.68 * _hs, 3)],
            "Neck": [0.0, 0.0, round(1.50 * _hs, 3)],
            "Chest": [0.0, 0.0, round(1.42 * _hs, 3)],
            "Pelvis": [0.0, 0.0, round(0.90 * _hs, 3)],
            "L_Shoulder": [round(0.21 * _sw, 3), 0.0, round(1.42 * _hs, 3)],
            "L_Elbow": [round(0.56 * _am, 3), -0.05, round(1.48 * _hs, 3)],
            "L_Wrist": [round(0.90 * _am, 3), _ay, round(_az, 3)],
            "R_Shoulder": [round(-0.21 * _sw, 3), 0.0, round(1.42 * _hs, 3)],
            "R_Elbow": [round(-0.56 * _am, 3), 0.08, round(1.49 * _hs, 3)],
            "R_Wrist": [round(-0.18 * _sw, 3), _ay, round(_az + 0.005 * _hs, 3)],
            "L_Hip": [round(0.13 * _sw, 3), 0.0, round(0.88 * _hs, 3)],
            "L_Foot": [round(0.44 * _hs, 3), 0.0, 0.0],
            "R_Hip": [round(-0.13 * _sw, 3), 0.0, round(0.88 * _hs, 3)],
            "R_Foot": [round(-0.44 * _hs, 3), 0.0, 0.0],
            "Bow_Top": [round(0.86 * _am, 3), _ay, round(2.32 * _hs, 3)],
            "Bow_Bottom": [round(0.80 * _am, 3), _ay, round(0.42 * _hs, 3)],
            "Kuchiwari": [0.0, _ay, round(_az + 0.003 * _hs, 3)],
        }

    # 3D座標の異常値・NaNサニタイズ（外れ値で頭上へ棒が突き抜ける等の描画破綻を防止）
    for _jk in _req_joint_keys:
        _pt = joints.get(_jk)
        _ipt = ideal_joints[_jk]
        if not isinstance(_pt, (list, tuple)) or len(_pt) != 3 or any(not math.isfinite(float(v)) for v in _pt):
            joints[_jk] = list(_ipt)
        else:
            _z_lo = 1.60 * height_scale if _jk == "Bow_Top" else (0.50 * height_scale if _jk in ("L_Wrist", "R_Wrist", "Kuchiwari") else 0.0)
            _z_hi = 2.55 * height_scale if _jk == "Bow_Top" else (0.90 * height_scale if _jk == "Bow_Bottom" else 2.05 * height_scale)
            joints[_jk] = [
                round(max(-1.25, min(1.25, float(_pt[0]))), 3),
                round(max(-0.55, min(0.55, float(_pt[1]))), 3),
                round(max(_z_lo, min(_z_hi, float(_pt[2]))), 3),
            ]

    _arrow_z_meas = round((joints["L_Wrist"][2] + joints["R_Wrist"][2]) * 0.5, 3)

    def _bow_curve_pts(bow_bot, grip, bow_top, bulge_x: float = 0.14):
        pts = []
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            # 握り(grip)から下弭(bow_bot)
            p = [bow_bot[i] * (1.0 - t) + grip[i] * t for i in range(3)]
            p[0] += bulge_x * 0.75 * math.sin(math.pi * t)
            pts.append(p)
        for t in (0.25, 0.5, 0.75, 1.0):
            # 握り(grip)から上弭(bow_top)
            p = [grip[i] * (1.0 - t) + bow_top[i] * t for i in range(3)]
            p[0] += bulge_x * math.sin(math.pi * t)
            pts.append(p)
        return pts

    # 骨格リンク定義（和弓は曲線トレースで描画するため除く）
    bones = [
        ("Head", "Neck", "#f43f5e", 5),
        ("Neck", "Chest", "#7a8c82", 6),
        ("Chest", "Pelvis", "#7a8c82", 7),
        # 押手リンク
        ("Chest", "L_Shoulder", "#7a8c82", 5),
        ("L_Shoulder", "L_Elbow", "#5b84c4", 5.5),
        ("L_Elbow", "L_Wrist", "#5b84c4", 5.5),
        # 妻手リンク
        ("Chest", "R_Shoulder", "#7a8c82", 5),
        ("R_Shoulder", "R_Elbow", "#c58b3a", 5.5),
        ("R_Elbow", "R_Wrist", "#c58b3a", 5.5),
        # 下半身リンク
        ("Pelvis", "L_Hip", "#7a8c82", 5),
        ("L_Hip", "L_Foot", "#7a8c82", 5),
        ("Pelvis", "R_Hip", "#7a8c82", 5),
        ("R_Hip", "R_Foot", "#7a8c82", 5),
    ]
    equipment_bones = [
        # 矢（L_Wrist から 口割 → R_Wrist への水平ベクトル）
        ("L_Wrist", "Kuchiwari", "#b8912f", 4),
        ("Kuchiwari", "R_Wrist", "#b8912f", 4),
        # 弦（Bow_Top -> R_Wrist -> Bow_Bottom）
        ("Bow_Top", "R_Wrist", "#a8a29e", 1.8),
        ("R_Wrist", "Bow_Bottom", "#a8a29e", 1.8),
    ]
    all_bones = bones + equipment_bones
    video_bones = bones if has_measured_skeleton else all_bones

    fig = go.Figure()

    # 1) 動画から推定した骨格を描画
    for bone_idx, (start, end, color, width) in enumerate(video_bones):
        p1 = joints[start]
        p2 = joints[end]
        fig.add_trace(go.Scatter3d(
            x=[p1[0], p2[0]],
            y=[p1[1], p2[1]],
            z=[p1[2], p2[2]],
            mode='lines',
            line=dict(color=color, width=width),
            hoverinfo='none',
            showlegend=bone_idx == 0,
            name=(
                "動画の会（解析骨格）" if has_measured_skeleton else "会の体格補正推定"
            ) if bone_idx == 0 else None,
            legendgroup="video_pose",
        ))

    # 和弓（曲線）を描画
    if not has_measured_skeleton:
        bow_pts = _bow_curve_pts(joints["Bow_Bottom"], joints["L_Wrist"], joints["Bow_Top"])
        fig.add_trace(go.Scatter3d(
            x=[p[0] for p in bow_pts],
            y=[p[1] for p in bow_pts],
            z=[p[2] for p in bow_pts],
            mode='lines',
            line=dict(color='#8a6bb0', width=4.5),
            hoverinfo='none',
            showlegend=False
        ))

    # 3) 関節ポイント（重なり防止のため文字ラベルは主要ランドマークのみ、全関節名はホバー表示）
    _hover_names = {
        "Head": "頭（中心）", "Neck": "頸", "Chest": "胸", "Pelvis": "丹田",
        "L_Shoulder": "押手肩", "L_Elbow": "押手肘", "L_Wrist": "角見(押手)",
        "R_Shoulder": "妻手肩", "R_Elbow": "妻手肘", "R_Wrist": "取懸け",
        "L_Hip": "左腰", "L_Foot": "左足", "R_Hip": "右腰", "R_Foot": "右足",
        "Bow_Top": "弓(本弭)", "Bow_Bottom": "弓(末弭)",
    }
    _visible_labels = {
        "Head": "頭", "L_Wrist": "押手", "R_Elbow": "妻手肘",
        "R_Wrist": "取懸け", "L_Foot": "左足", "R_Foot": "右足",
    }
    derived_equipment_keys = {"Bow_Top", "Bow_Bottom", "Kuchiwari"}
    joint_keys_body = (
        [key for key in joints if key not in derived_equipment_keys]
        if has_measured_skeleton
        else [key for key in joints if key != "Kuchiwari"]
    )
    jx = [joints[k][0] for k in joint_keys_body]
    jy = [joints[k][1] for k in joint_keys_body]
    jz = [joints[k][2] for k in joint_keys_body]
    j_texts = [_visible_labels.get(k, "") for k in joint_keys_body]
    j_hovers = [_hover_names.get(k, k) for k in joint_keys_body]

    fig.add_trace(go.Scatter3d(
        x=jx, y=jy, z=jz,
        mode='markers+text',
        marker=dict(size=4.2, color='#2b4c7e'),
        text=j_texts,
        hovertext=j_hovers,
        textposition="top center",
        textfont=dict(size=9.5, color='rgba(120,113,108,0.95)'),
        hoverinfo='text',
        showlegend=False
    ))

    if has_measured_skeleton and has_ideal_reference and show_ideal_reference:
        reference_x: list[float | None] = []
        reference_y: list[float | None] = []
        reference_z: list[float | None] = []
        for start, end, _, _ in all_bones:
            for joint_key in (start, end):
                point = ideal_joints[joint_key]
                reference_x.append(point[0])
                reference_y.append(point[1])
                reference_z.append(point[2])
            reference_x.append(None)
            reference_y.append(None)
            reference_z.append(None)
        reference_bow_pts = _bow_curve_pts(
            ideal_joints["Bow_Bottom"],
            ideal_joints["L_Wrist"],
            ideal_joints["Bow_Top"],
        )
        reference_x.extend(point[0] for point in reference_bow_pts)
        reference_y.extend(point[1] for point in reference_bow_pts)
        reference_z.extend(point[2] for point in reference_bow_pts)
        fig.add_trace(go.Scatter3d(
            x=reference_x,
            y=reference_y,
            z=reference_z,
            mode='lines',
            line=dict(color='#d946ef', width=4, dash='dash'),
            hoverinfo='skip',
            showlegend=True,
            name="基準となる会（参考モデル）",
            legendgroup="reference_pose",
        ))
        fig.add_trace(go.Scatter3d(
            x=[ideal_joints[key][0] for key in _req_joint_keys],
            y=[ideal_joints[key][1] for key in _req_joint_keys],
            z=[ideal_joints[key][2] for key in _req_joint_keys],
            mode='markers',
            marker=dict(size=3.5, color='#d946ef', symbol='diamond'),
            hovertext=[_hover_names.get(key, key) for key in _req_joint_keys],
            hoverinfo='text',
            showlegend=False,
            legendgroup="reference_pose",
        ))

    # 口割を専用マーカーで描画（赤系ダイヤモンド）
    if not has_measured_skeleton:
        kw = joints["Kuchiwari"]
        fig.add_trace(go.Scatter3d(
            x=[kw[0]], y=[kw[1]], z=[kw[2]],
            mode='markers+text',
            marker=dict(
                size=5.0,
                color='#e11d48',
                symbol='diamond',
                line=dict(color='#fff1f2', width=1)
            ),
            text=["口割"],
            textposition="middle right",
            textfont=dict(size=9.5, color='#e11d48', family='sans-serif'),
            hovertext="口割：矢が上唇〜人中に触れる基準点<br>毎回同じ高さに収めることで矢所が安定",
            hoverinfo='text',
            showlegend=True,
            name="口割（矢の高さ基準点）"
        ))
    
    # 真上（俯瞰）ビュー時は肩・矢筋の基準ライン（y=-0.10）、それ以外は三重十文字の鉛直基準軸
    if view_mode == "top":
        x_limit = max(1.1, 1.05 * arm_scale)
        fig.add_trace(go.Scatter3d(
            x=[-x_limit, x_limit],
            y=[-0.10, -0.10],
            z=[_arrow_z_meas, _arrow_z_meas],
            mode='lines',
            line=dict(color='rgba(148, 163, 184, 0.70)', width=2, dash='dot'),
            hoverinfo='none',
            showlegend=True,
            name="第4のねらい（矢筋基準線）"
        ))
    else:
        fig.add_trace(go.Scatter3d(
            x=[0.0, 0.0],
            y=[0.0, 0.0],
            z=[0.0, 1.85 * height_scale],
            mode='lines',
            line=dict(color='rgba(16, 185, 129, 0.45)', width=1.8, dash='dot'),
            hoverinfo='none',
            showlegend=True,
            name="三重十文字・鉛直基準軸"
        ))

    visible_joints = [joints[key] for key in joint_keys_body]
    if has_measured_skeleton and has_ideal_reference and show_ideal_reference:
        visible_joints.extend(ideal_joints.values())
    x_range_max = max(0.70, max(abs(point[0]) for point in visible_joints) + 0.20)
    y_range_max = max(0.35, max(abs(point[1]) for point in visible_joints) + 0.15)
    z_range_max = max(1.90 * height_scale, max(point[2] for point in visible_joints) + 0.15)

    if view_mode == "top":
        camera_cfg = dict(
            eye=dict(x=0.0, y=-0.001, z=3.20),
            center=dict(x=0.0, y=0.0, z=0.0),
            up=dict(x=0.0, y=1.0, z=0.0)
        )
    elif view_mode == "left_side":
        # 押手側（的側 +X方向）から真横に見て、胴造りの反り・屈み・押手/弓の垂直線を確認
        camera_cfg = dict(
            eye=dict(x=2.85, y=0.0, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )
    elif view_mode == "right_side":
        # 妻手（勝手側 -X方向）から真横に見て、妻手肘の収まり・張り出し・取り懸けの奥行きを確認
        camera_cfg = dict(
            eye=dict(x=-2.85, y=0.0, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )
    else:
        camera_cfg = dict(
            eye=dict(x=0.0, y=-2.85, z=0.18),
            center=dict(x=0.0, y=0.0, z=-0.05),
            up=dict(x=0.0, y=0.0, z=1.0)
        )

    fig.update_layout(
        scene=dict(
            xaxis=dict(title='左右', range=[-x_range_max, x_range_max], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            yaxis=dict(title='前後', range=[-y_range_max, y_range_max], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            zaxis=dict(title='天地', range=[-0.15, z_range_max], backgroundcolor='rgba(0,0,0,0)', gridcolor='rgba(120,113,108,0.25)', linecolor='rgba(120,113,108,0.25)', color='rgba(120,113,108,0.95)'),
            camera=camera_cfg,
            aspectmode='data'
        ),
        paper_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=5, r=5, t=30, b=5),
        height=420,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="center",
            x=0.5,
            font=dict(size=10)
        )
    )
    return fig
