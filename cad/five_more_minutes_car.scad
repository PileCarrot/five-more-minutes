/* =========================================================
   Five More Minutes — 桌面机器人小车 参数化模型 (OpenSCAD)
   ---------------------------------------------------------
   用法：
     1. 改下面的 part，按 F6 渲染，再 File > Export > Export as STL
        part = "assembly"  整体装配预览（不要导出这个）
        part = "base"      底盘（已翻转成打印朝向）
        part = "shell"     车壳（已翻转成打印朝向）
        part = "stand"     手机支架
        part = "test"      小测试件：先打这个，验证电机套筒和万向球凸台
     2. 所有尺寸单位 mm。标【实测】的参数，装之前用尺子量一下。
   坐标：x = 车头方向，y = 车的左侧，z = 向上
   ========================================================= */

part = "assembly";

$fn = 48;
tol = 0.3;              // 配合间隙，太紧就改到 0.4–0.5

// ===== 手机：iPhone 13 + 壳（每边约 +3mm）=====
phone_w = 71.5 + 2*3;   // 77.5
phone_h = 146.7 + 2*3;  // 152.7
phone_t = 7.65 + 2*3;   // 13.65  【实测】带壳厚度
tilt    = 15;           // 手机后仰角度（0 = 竖直）

// ===== 轮子 / N20 电机 =====
wheel_d   = 32;         // Pololu 32x7mm
wheel_w   = 7;
wheel_gap = 1.5;        // 轮子内侧到车身的间隙（受电机轴长度限制）
motor_w   = 12;         // N20 截面宽（水平放，沿前后方向）
motor_h   = 10;         // N20 截面高（竖直）
motor_total_len = 30.5; // 含编码器、不含轴
tube_len  = 20;         // 电机套筒长度（从车身侧边往里）
tube_wall = 1.6;
motor_win_w = 20;      // 底板中间电机开窗的宽度（前后方向）

// ===== 万向球 Pololu 3/8" =====
caster_h            = 10.2;  // 不加垫片
caster_hole_spacing = 13.5;
caster_hole_d       = 2.4;
caster_boss_d       = 24;
caster_nut_d        = 6.5;   // 顶部给 #2 螺母留的沉孔
caster_screw_engage = 6;     // 螺丝在凸台里保留的长度

// ===== 车身 =====
body_L  = 110;
body_W  = 86;
plate_t = 3;
wall    = 2;
inner_h = 30;           // 壳内净高（放板子和杜邦线）
lid_t   = 3;
corner_inset  = 6;
screw_clear_d = 3.2;    // M3 穿孔
screw_tap_d   = 2.6;    // M3 自攻底孔

// ===== 红外 Maker Reflect x4（防掉桌）=====
ir_w      = 8.4;
ir_t      = 4.2;
ir_gap    = 5;          // 传感器底面离桌面高度（最佳约 3mm，可调）
ir_hole_d = 2.5;
ir_y      = 22;

// ===== ToF 测距窗口（VL53L3CX 板 18x15，贴在前壁内侧）=====
tof_win_w = 12;
tof_win_h = 8;

// ===== 微动开关：标准 V 型 "GAME SWITCH"（按照片和尺子估算）=====
sw_l   = 27.8;          // 本体长（杠杆方向）
sw_t   = 10.3;          // 本体厚
sw_hgt = 15.9;          // 本体高（不含杠杆和引脚）
sw_term_len = 11;       // 本体一端伸出的引脚长度（杠杆的另一端）
sw_lever_over = 13;     // 杠杆伸出本体另一端的长度
sw_lever_relief = 5;    // 杠杆下方让位槽深度

// ===== 手机支架 =====
stand_x = 15;           // 支架在车顶的前后位置
rail_t  = 3;
rail_h  = 15;
back_h  = 90;
back_t  = 3;
ledge_h = 18;           // 托台高度，要 >= sw_hgt + 1.5
lip_t   = 3;
lip_h   = 6;
base_t  = 3;

// ===== 派生量（一般不用改）=====
axle_below_plate = (motor_h + tol)/2;
plate_bottom_z   = wheel_d/2 + axle_below_plate;   // 底板底面离地高度
caster_boss_h    = plate_bottom_z - caster_h;      // 万向球垫高凸台
axle_x     = -body_L/2 + 28;
caster_x   =  body_L/2 - 16;
ir_leg_len = plate_bottom_z - ir_gap - ir_t;
tube_ox    = motor_w + tol + 2*tube_wall;
tube_oz    = motor_h + tol + tube_wall;
ir_pos = [[ body_L/2-8,  ir_y], [ body_L/2-8, -ir_y],
          [-body_L/2+8,  ir_y], [-body_L/2+8, -ir_y]];
corners = [for (sx=[-1,1], sy=[-1,1])
           [sx*(body_L/2-corner_inset), sy*(body_W/2-corner_inset)]];

sw_w = phone_w + 2*tol + 2*rail_t;   // 支架宽
pt   = phone_t + tol;
xf   = pt + lip_t;                   // 托台前沿

function rx(x,z) = x*cos(tilt) - z*sin(tilt);
function rz(x,z) = x*sin(tilt) + z*cos(tilt);
lift = base_t + back_t*sin(tilt) + ledge_h*cos(tilt);

stand_bx0 = rx(-back_t, back_h) - 2;
stand_bx1 = rx(xf, -ledge_h) + 2;
stand_screws = [[stand_bx0+6,  sw_w/2-10], [stand_bx0+6, -(sw_w/2-10)],
                [stand_bx1-6,  sw_w/2-10], [stand_bx1-6, -(sw_w/2-10)]];
// 开关走线通道穿出支架底面的位置
ch_z = -((pt/2)*sin(tilt) + lift)/cos(tilt);
ch_x = rx(pt/2, ch_z);

echo(str("底板底面离地 = ", plate_bottom_z, " mm；万向球凸台高 = ", caster_boss_h, " mm"));

// =========================================================
// 底盘：底板 + 电机套筒 + 万向球凸台 + 红外支脚
// 本地坐标：底板底面 z=0，向下的结构 z<0
// =========================================================
module motor_tube(s) {
    y0 = (s > 0) ? body_W/2 - tube_len : -body_W/2;
    translate([axle_x - tube_ox/2, y0, -tube_oz]) cube([tube_ox, tube_len, tube_oz + 0.01]);
}
module motor_channel(s) {
    y0 = (s > 0) ? body_W/2 - tube_len - 1 : -body_W/2 - 1;
    translate([axle_x - (motor_w+tol)/2, y0, -(motor_h+tol)])
        cube([motor_w + tol, tube_len + 2, motor_h + tol]);
}

module base() {
    difference() {
        union() {
            translate([-body_L/2, -body_W/2, 0]) cube([body_L, body_W, plate_t]);
            for (s = [-1, 1]) motor_tube(s);
            translate([caster_x, 0, -caster_boss_h])
                cylinder(d = caster_boss_d, h = caster_boss_h + 0.01);
            for (p = ir_pos)
                translate([p[0] - (ir_w+2)/2, p[1] - 6, -ir_leg_len])
                    cube([ir_w + 2, 12, ir_leg_len + 0.01]);
        }
        // 电机插槽（电机从侧面插进去，齿轮箱端面和车身侧边齐平）
        for (s = [-1, 1]) motor_channel(s);
        // 两个电机之间整段打通：方便把电机从侧面推进套筒，编码器可以往上探，也当走线孔
        translate([axle_x - motor_win_w/2, -(body_W/2 - tube_len), -1])
            cube([motor_win_w, body_W - 2*tube_len, plate_t + 2]);
        // 扎带孔（扎带绕过套筒固定电机）
        for (s = [-1, 1], sx = [-1, 1])
            translate([axle_x + sx*(tube_ox/2 + 2) - 1.25, s*(body_W/2 - tube_len/2) - 2, -1])
                cube([2.5, 4, plate_t + 2]);
        // 万向球螺丝孔 + 顶部螺母沉孔
        for (dy = [-1, 1] * caster_hole_spacing/2) {
            translate([caster_x, dy, -caster_boss_h - 1])
                cylinder(d = caster_hole_d, h = caster_boss_h + plate_t + 2);
            cb = caster_boss_h + plate_t - caster_screw_engage;
            translate([caster_x, dy, plate_t - cb]) cylinder(d = caster_nut_d, h = cb + 1);
        }
        // 红外传感器固定孔 + 走线孔
        for (p = ir_pos) {
            translate([p[0], p[1], -ir_leg_len - 1]) cylinder(d = ir_hole_d, h = 9);
            translate([p[0] - 2.5, p[1] + sign(p[1])*9 - 2, -1]) cube([5, 4, plate_t + 2]);
        }
        // 和车壳连接的四角螺丝孔
        for (c = corners) translate([c[0], c[1], -1]) cylinder(d = screw_clear_d, h = plate_t + 2);
    }
}

// =========================================================
// 车壳：四壁 + 顶盖（底部敞开，扣在底板上）
// 本地坐标：底板顶面 z=0
// =========================================================
module shell() {
    H = inner_h + lid_t;
    difference() {
        union() {
            difference() {
                translate([-body_L/2, -body_W/2, 0]) cube([body_L, body_W, H]);
                translate([-body_L/2 + wall, -body_W/2 + wall, -1])
                    cube([body_L - 2*wall, body_W - 2*wall, inner_h + 1]);
            }
            for (c = corners) translate([c[0] - 4, c[1] - 4, 0]) cube([8, 8, inner_h + 0.01]);
        }
        for (c = corners) translate([c[0], c[1], -1]) cylinder(d = screw_tap_d, h = 14);
        // 前面 ToF 窗口
        translate([body_L/2 - wall - 1, -tof_win_w/2, inner_h/2 - tof_win_h/2])
            cube([wall + 2, tof_win_w, tof_win_h]);
        // 后面 USB-C 线缺口
        translate([-body_L/2 - 1, -7, -1]) cube([wall + 2, 14, 10]);
        // 顶盖上的支架螺丝孔（M3 从壳内往上拧进支架）
        for (p = stand_screws)
            translate([stand_x + p[0], p[1], inner_h - 1]) cylinder(d = screw_clear_d, h = lid_t + 2);
        // 顶盖上的开关走线孔
        translate([stand_x + ch_x - 8, -16, inner_h - 1]) cube([16, 24, lid_t + 2]);
    }
}

// =========================================================
// 手机支架：托台 + 前挡 + 侧挡 + 靠背，整体后仰 tilt 度
// 托台里埋微动开关，杠杆从托台表面伸出，被手机底边压下
// =========================================================
module place_cradle() { translate([0, 0, lift]) rotate([0, -tilt, 0]) children(); }

module cradle_solid() {
    translate([-back_t, -sw_w/2, -ledge_h]) cube([back_t + xf, sw_w, ledge_h]);          // 托台
    translate([-back_t, -sw_w/2, -ledge_h]) cube([back_t, sw_w, ledge_h + back_h]);      // 靠背
    translate([pt, -sw_w/2, -0.01]) cube([lip_t, sw_w, lip_h]);                         // 前挡
    for (s = [-1, 1])
        translate([0, (s > 0) ? sw_w/2 - rail_t : -sw_w/2, -0.01]) cube([pt, rail_t, rail_h]); // 侧挡
}
module cradle_cuts() {
    // 微动开关槽（开关本体顶面和托台表面齐平）
    translate([pt/2 - (sw_t + tol)/2, -(sw_l + tol)/2, -(sw_hgt + tol)])
        cube([sw_t + tol, sw_l + tol, sw_hgt + tol + 1]);
    // 本体一端伸出的引脚（-y 方向）
    translate([pt/2 - (sw_t + tol)/2, -(sw_l + tol)/2 - sw_term_len, -(sw_hgt + tol)])
        cube([sw_t + tol, sw_term_len + 0.01, sw_hgt + tol + 1]);
    // 杠杆伸出端下方的让位槽（+y 方向），杠杆被压下时不会顶到托台
    translate([pt/2 - 3, (sw_l + tol)/2 - 0.01, -sw_lever_relief])
        cube([6, sw_lever_over, sw_lever_relief + 1]);
    // 底部引脚 / 走线通道，一直通到支架底面
    translate([pt/2 - 4, -12, -(ledge_h + 80)]) cube([8, 16, 80 + ledge_h - sw_hgt]);
}

module stand() {
    difference() {
        union() {
            translate([stand_bx0, -sw_w/2, 0]) cube([stand_bx1 - stand_bx0, sw_w, base_t]);
            place_cradle() cradle_solid();
            // 托台下方的实心支撑
            hull() {
                place_cradle() translate([-back_t, -sw_w/2, -ledge_h]) cube([back_t + xf, sw_w, 0.01]);
                translate([rx(-back_t, 0), -sw_w/2, 0])
                    cube([rx(xf, -ledge_h) - rx(-back_t, 0), sw_w, base_t]);
            }
            // 两侧三角加强筋
            for (s = [-1, 1]) hull() {
                place_cradle()
                    translate([-back_t, (s > 0) ? sw_w/2 - rail_t : -sw_w/2, -ledge_h])
                        cube([back_t, rail_t, ledge_h + back_h]);
                translate([stand_bx0 + 2, (s > 0) ? sw_w/2 - rail_t : -sw_w/2, 0])
                    cube([rx(-back_t, 0) - (stand_bx0 + 2) + 1, rail_t, base_t]);
            }
            // 螺丝柱
            for (p = stand_screws) translate([p[0], p[1], 0]) cylinder(d = 8, h = 8);
        }
        place_cradle() cradle_cuts();
        for (p = stand_screws) translate([p[0], p[1], -1]) cylinder(d = screw_tap_d, h = 10);
    }
}

// =========================================================
// 测试件：一个电机套筒 + 万向球凸台 + 中间连接条
// =========================================================
module test_piece() {
    intersection() {
        base();
        union() {
            translate([axle_x - 12, body_W/2 - tube_len - 2, -60]) cube([24, tube_len + 3, 120]);
            translate([caster_x - 13, -13, -60]) cube([26, 26, 120]);
            translate([axle_x - 12, 5, -60]) cube([caster_x - axle_x + 25, 18, 120]);
        }
    }
}

// =========================================================
// 装配预览
// =========================================================
module assembly() {
    translate([0, 0, plate_bottom_z]) {
        color("lightgray") base();
        translate([0, 0, plate_t]) color("white", 0.9) shell();
        translate([stand_x, 0, plate_t + inner_h + lid_t]) color("orange") stand();
        %translate([stand_x, 0, plate_t + inner_h + lid_t]) place_cradle()
            translate([0, -phone_w/2, 0]) cube([phone_t, phone_w, phone_h]);   // 手机（透明）
    }
    for (s = [-1, 1]) color("black")
        translate([axle_x, s*(body_W/2 + wheel_gap + wheel_w/2), wheel_d/2])
            rotate([90, 0, 0]) cylinder(d = wheel_d, h = wheel_w, center = true);
    %translate([caster_x, 0, 9.525/2]) sphere(d = 9.525);                       // 万向球
}

if (part == "assembly")   assembly();
else if (part == "base")  rotate([180, 0, 0]) base();
else if (part == "shell") rotate([180, 0, 0]) shell();
else if (part == "stand") stand();
else if (part == "test")  rotate([180, 0, 0]) test_piece();
