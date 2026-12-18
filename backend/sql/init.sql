-- ============================================================
-- 巡检机器人 - 隐患排查管理系统 数据库初始化脚本
-- 适用版本: MySQL 8.0+
-- 执行方式: mysql -u root -p < init.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS hazard_inspection DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE hazard_inspection;

SET FOREIGN_KEY_CHECKS = 0;

-- ============================================================
-- 一、系统基础表
-- ============================================================

-- 部门表
DROP TABLE IF EXISTS sys_department;
CREATE TABLE sys_department (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '部门ID',
  name        VARCHAR(100) NOT NULL COMMENT '部门名称',
  parent_id   BIGINT DEFAULT 0 COMMENT '上级部门ID, 0为顶级',
  leader      VARCHAR(50) COMMENT '部门负责人',
  phone       VARCHAR(20) COMMENT '联系电话',
  remark      VARCHAR(255) COMMENT '备注',
  status      TINYINT DEFAULT 1 COMMENT '状态 1启用 0停用',
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间'
) ENGINE=InnoDB COMMENT='部门表';

-- 角色表
DROP TABLE IF EXISTS sys_role;
CREATE TABLE sys_role (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '角色ID',
  code        VARCHAR(50) NOT NULL UNIQUE COMMENT '角色编码',
  name        VARCHAR(50) NOT NULL COMMENT '角色名称',
  description VARCHAR(255) COMMENT '角色描述',
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间'
) ENGINE=InnoDB COMMENT='角色表';

-- 用户表
DROP TABLE IF EXISTS sys_user;
CREATE TABLE sys_user (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户ID',
  username      VARCHAR(50) NOT NULL UNIQUE COMMENT '登录账号',
  password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希(bcrypt)',
  real_name     VARCHAR(50) COMMENT '姓名',
  mobile        VARCHAR(20) COMMENT '手机号',
  avatar        VARCHAR(255) COMMENT '头像URL',
  department_id BIGINT COMMENT '所属部门ID',
  role_id       BIGINT COMMENT '角色ID',
  openid        VARCHAR(64) COMMENT '微信openid',
  status        TINYINT DEFAULT 1 COMMENT '状态 1启用 0禁用',
  last_login_at DATETIME COMMENT '最后登录时间',
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at    DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  KEY idx_department (department_id),
  KEY idx_role (role_id),
  KEY idx_openid (openid)
) ENGINE=InnoDB COMMENT='用户表';

-- 字典表
DROP TABLE IF EXISTS sys_dict;
CREATE TABLE sys_dict (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '字典ID',
  dict_type   VARCHAR(50) NOT NULL COMMENT '字典类型编码',
  dict_label  VARCHAR(50) NOT NULL COMMENT '字典标签(显示名)',
  dict_value  VARCHAR(50) NOT NULL COMMENT '字典值',
  sort        INT DEFAULT 0 COMMENT '排序',
  status      TINYINT DEFAULT 1 COMMENT '状态 1启用 0停用',
  remark      VARCHAR(255) COMMENT '备注',
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  KEY idx_type (dict_type)
) ENGINE=InnoDB COMMENT='数据字典表';

-- 意见反馈表
DROP TABLE IF EXISTS sys_feedback;
CREATE TABLE sys_feedback (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '反馈ID',
  user_id     BIGINT COMMENT '反馈用户ID',
  content     TEXT NOT NULL COMMENT '反馈内容',
  contact     VARCHAR(50) COMMENT '联系方式',
  status      TINYINT DEFAULT 0 COMMENT '状态 0待处理 1已处理',
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '反馈时间',
  KEY idx_user (user_id)
) ENGINE=InnoDB COMMENT='意见反馈表';

-- 操作日志表
DROP TABLE IF EXISTS sys_operation_log;
CREATE TABLE sys_operation_log (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '日志ID',
  user_id     BIGINT COMMENT '操作用户ID',
  username    VARCHAR(50) COMMENT '操作用户名',
  module      VARCHAR(50) COMMENT '操作模块',
  action      VARCHAR(100) COMMENT '操作动作',
  method      VARCHAR(10) COMMENT '请求方法',
  url         VARCHAR(255) COMMENT '请求URL',
  ip          VARCHAR(50) COMMENT '请求IP',
  params      TEXT COMMENT '请求参数',
  status      TINYINT DEFAULT 1 COMMENT '状态 1成功 0失败',
  cost_ms     INT COMMENT '耗时(毫秒)',
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  KEY idx_user (user_id)
) ENGINE=InnoDB COMMENT='操作日志表';

-- 标化建设文档表
DROP TABLE IF EXISTS sys_doc;
CREATE TABLE sys_doc (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '文档ID',
  title          VARCHAR(200) NOT NULL COMMENT '文档标题',
  category       VARCHAR(50) COMMENT '分类: 安全制度/规范文件/检查标准/应急预案',
  file_path      VARCHAR(255) NOT NULL COMMENT '文件存储路径',
  file_name      VARCHAR(255) COMMENT '原始文件名',
  file_size      BIGINT DEFAULT 0 COMMENT '文件大小(字节)',
  file_type      VARCHAR(20) COMMENT '文件类型',
  publisher_id   BIGINT COMMENT '上传人ID',
  download_count INT DEFAULT 0 COMMENT '下载次数',
  status         TINYINT DEFAULT 1 COMMENT '状态 1上架 0下架',
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间'
) ENGINE=InnoDB COMMENT='标化建设文档表';

-- ============================================================
-- 二、风险点 / 危险源表
-- ============================================================

-- 风险点表
DROP TABLE IF EXISTS risk_point;
CREATE TABLE risk_point (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '风险点ID',
  code          VARCHAR(50) NOT NULL UNIQUE COMMENT '风险点编码',
  name          VARCHAR(100) NOT NULL COMMENT '风险点名称',
  location      VARCHAR(255) COMMENT '具体位置',
  category      VARCHAR(50) COMMENT '风险点类别',
  risk_level    VARCHAR(20) DEFAULT '黄' COMMENT '风险等级: 红/橙/黄/蓝',
  latitude      DECIMAL(10,6) COMMENT '纬度',
  longitude     DECIMAL(10,6) COMMENT '经度',
  qr_content    VARCHAR(255) COMMENT '二维码内容(扫码唯一标识)',
  qr_code       VARCHAR(255) COMMENT '二维码图片路径',
  department_id BIGINT COMMENT '责任部门ID',
  manager       VARCHAR(50) COMMENT '责任人',
  description   TEXT COMMENT '风险点描述',
  status        TINYINT DEFAULT 1 COMMENT '状态 1启用 0停用',
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at    DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  KEY idx_dept (department_id)
) ENGINE=InnoDB COMMENT='风险点表';

-- 危险源表
DROP TABLE IF EXISTS danger_source;
CREATE TABLE danger_source (
  id               BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '危险源ID',
  risk_point_id    BIGINT NOT NULL COMMENT '所属风险点ID',
  name             VARCHAR(100) NOT NULL COMMENT '危险源名称',
  source_type      VARCHAR(50) COMMENT '危险源类型',
  risk_level       VARCHAR(20) DEFAULT '黄' COMMENT '风险等级: 红/橙/黄/蓝',
  description      TEXT COMMENT '危险源描述',
  control_measures TEXT COMMENT '管控措施',
  status           TINYINT DEFAULT 1 COMMENT '状态 1启用 0停用',
  created_at       DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  KEY idx_risk_point (risk_point_id)
) ENGINE=InnoDB COMMENT='危险源表';

-- ============================================================
-- 三、隐患表
-- ============================================================

-- 隐患表
DROP TABLE IF EXISTS hazard;
CREATE TABLE hazard (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '隐患ID',
  hazard_no          VARCHAR(50) NOT NULL UNIQUE COMMENT '隐患编号',
  title              VARCHAR(200) NOT NULL COMMENT '隐患标题',
  description        TEXT COMMENT '隐患描述',
  hazard_type        VARCHAR(50) COMMENT '隐患类型',
  risk_level         VARCHAR(20) DEFAULT '一般' COMMENT '风险等级: 重大/较大/一般/低',
  risk_point_id      BIGINT COMMENT '关联风险点ID',
  danger_source_id   BIGINT COMMENT '关联危险源ID',
  images             TEXT COMMENT '图片路径(JSON数组)',
  status             VARCHAR(20) DEFAULT '待审核' COMMENT '状态: 待审核/待整改/整改中/待验收/已完成/已驳回',
  source             VARCHAR(20) DEFAULT '随手拍' COMMENT '来源: 随手拍/巡检/AI识别/后台录入',
  report_user_id     BIGINT NOT NULL COMMENT '上报人ID',
  report_time        DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '上报时间',
  audit_user_id      BIGINT COMMENT '审核人ID',
  audit_time         DATETIME COMMENT '审核时间',
  audit_remark       VARCHAR(255) COMMENT '审核意见',
  rectify_user_id    BIGINT COMMENT '整改负责人ID',
  rectify_deadline   DATETIME COMMENT '整改期限',
  rectify_start_time DATETIME COMMENT '整改开始时间',
  rectify_finish_time DATETIME COMMENT '整改完成时间',
  rectify_measures   TEXT COMMENT '整改措施',
  rectify_images     TEXT COMMENT '整改照片(JSON数组)',
  verify_user_id     BIGINT COMMENT '验收人ID',
  verify_time        DATETIME COMMENT '验收时间',
  verify_remark      VARCHAR(255) COMMENT '验收意见',
  ai_record_id       BIGINT COMMENT '关联AI识别记录ID',
  created_at         DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at         DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  KEY idx_status (status),
  KEY idx_risk_point (risk_point_id),
  KEY idx_reporter (report_user_id),
  KEY idx_rectifier (rectify_user_id)
) ENGINE=InnoDB COMMENT='隐患表';

-- 隐患处理记录表
DROP TABLE IF EXISTS hazard_process;
CREATE TABLE hazard_process (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',
  hazard_id  BIGINT NOT NULL COMMENT '隐患ID',
  action     VARCHAR(20) COMMENT '动作: 上报/审核/分配/整改/验收/驳回',
  user_id    BIGINT COMMENT '操作人ID',
  remark     VARCHAR(500) COMMENT '处理说明',
  images     TEXT COMMENT '图片(JSON数组)',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
  KEY idx_hazard (hazard_id)
) ENGINE=InnoDB COMMENT='隐患处理记录表';

-- ============================================================
-- 四、巡检表
-- ============================================================

-- 巡检任务表
DROP TABLE IF EXISTS inspection_task;
CREATE TABLE inspection_task (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '任务ID',
  task_no       VARCHAR(50) NOT NULL UNIQUE COMMENT '任务编号',
  title         VARCHAR(200) NOT NULL COMMENT '任务名称',
  risk_point_id BIGINT COMMENT '巡检风险点ID',
  frequency     VARCHAR(20) DEFAULT '每周' COMMENT '巡检频次: 每日/每周/每月',
  assignee_id   BIGINT COMMENT '巡检人ID',
  plan_time     DATETIME COMMENT '计划巡检时间',
  deadline      DATETIME COMMENT '截止时间',
  status        VARCHAR(20) DEFAULT '待巡检' COMMENT '状态: 待巡检/已巡检/超期',
  remark        VARCHAR(255) COMMENT '备注',
  created_by    BIGINT COMMENT '创建人ID',
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  KEY idx_assignee (assignee_id),
  KEY idx_status (status)
) ENGINE=InnoDB COMMENT='巡检任务表';

-- 巡检记录表
DROP TABLE IF EXISTS inspection_record;
CREATE TABLE inspection_record (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',
  task_id       BIGINT COMMENT '关联巡检任务ID(可为空)',
  risk_point_id BIGINT NOT NULL COMMENT '巡检风险点ID',
  inspector_id  BIGINT NOT NULL COMMENT '巡检人ID',
  inspect_time  DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '巡检时间',
  check_result  VARCHAR(20) DEFAULT '正常' COMMENT '巡检结果: 正常/异常/存在隐患',
  description   TEXT COMMENT '现场备注',
  images        TEXT COMMENT '现场照片(JSON数组)',
  qr_content    VARCHAR(255) COMMENT '扫码内容',
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  KEY idx_inspector (inspector_id),
  KEY idx_risk_point (risk_point_id),
  KEY idx_task (task_id)
) ENGINE=InnoDB COMMENT='巡检记录表';

-- ============================================================
-- 五、AI识别表
-- ============================================================

DROP TABLE IF EXISTS ai_record;
CREATE TABLE ai_record (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',
  image_path   VARCHAR(255) NOT NULL COMMENT '识别图片路径',
  hazard_type  VARCHAR(50) COMMENT '识别隐患类别',
  risk_level   VARCHAR(20) COMMENT '风险等级',
  description  TEXT COMMENT '隐患描述',
  suggestion   TEXT COMMENT '整改建议',
  confidence   INT COMMENT '识别置信度(0-100)',
  result_json  TEXT COMMENT '原始识别结果JSON',
  source       VARCHAR(20) DEFAULT 'AI识别' COMMENT '来源',
  status       VARCHAR(20) DEFAULT '待处理' COMMENT '状态: 待处理/已转为隐患/已忽略',
  user_id      BIGINT COMMENT '识别用户ID',
  hazard_id    BIGINT COMMENT '转为隐患后的隐患ID',
  created_at   DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '识别时间',
  KEY idx_user (user_id),
  KEY idx_status (status)
) ENGINE=InnoDB COMMENT='AI识别记录表';

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================
-- 六、种子数据
-- ============================================================

-- 角色
INSERT INTO sys_role (code, name, description) VALUES
('admin', '系统管理员', '拥有系统全部权限'),
('manager', '安全管理员', '负责隐患审核、整改分配、验收销号'),
('inspector', '巡检员', '负责现场巡检打卡、隐患上报'),
('worker', '员工', '隐患上报、随手拍');

-- 部门
INSERT INTO sys_department (name, leader, phone, remark) VALUES
('安全管理部', '王五', '13800000005', '安全监督管理部门'),
('生产一部', '张三', '13800000001', '生产车间一部'),
('生产二部', '李四', '13800000002', '生产车间二部'),
('设备部', '赵六', '13800000006', '设备维护保养部门'),
('综合管理部', '孙七', '13800000007', '行政后勤管理部门');

-- 用户 (默认密码均为 123456)
-- admin / 123456
INSERT INTO sys_user (username, password_hash, real_name, mobile, department_id, role_id, status) VALUES
('admin', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '系统管理员', '13900000000', 1, 1, 1),
('zhangsan', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '张三', '13800000001', 2, 4, 1),
('lisi', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '李四', '13800000002', 3, 3, 1),
('wangwu', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '王五', '13800000005', 1, 2, 1),
('zhaoliu', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '赵六', '13800000006', 4, 3, 1),
('sunqi', '$2b$12$rhqCmqVD0oJON.kzJHK4T.8z7YjI4VJFUR.xBc7ob1O5FH9ZSKaZ6', '孙七', '13800000007', 5, 4, 1);

-- 数据字典
INSERT INTO sys_dict (dict_type, dict_label, dict_value, sort) VALUES
-- 隐患类型
('hazard_type', '电气安全', '电气安全', 1),
('hazard_type', '消防安全', '消防安全', 2),
('hazard_type', '机械安全', '机械安全', 3),
('hazard_type', '危化品安全', '危化品安全', 4),
('hazard_type', '高处作业', '高处作业', 5),
('hazard_type', '安全防护', '安全防护', 6),
('hazard_type', '环境隐患', '环境隐患', 7),
('hazard_type', '其他', '其他', 8),
-- 隐患风险等级
('hazard_level', '重大', '重大', 1),
('hazard_level', '较大', '较大', 2),
('hazard_level', '一般', '一般', 3),
('hazard_level', '低', '低', 4),
-- 隐患状态
('hazard_status', '待审核', '待审核', 1),
('hazard_status', '待整改', '待整改', 2),
('hazard_status', '整改中', '整改中', 3),
('hazard_status', '待验收', '待验收', 4),
('hazard_status', '已完成', '已完成', 5),
('hazard_status', '已驳回', '已驳回', 6),
-- 风险点等级
('risk_level', '红', '红色(重大风险)', 1),
('risk_level', '橙', '橙色(较大风险)', 2),
('risk_level', '黄', '黄色(一般风险)', 3),
('risk_level', '蓝', '蓝色(低风险)', 4),
-- 风险点类别
('risk_point_category', '生产车间', '生产车间', 1),
('risk_point_category', '仓储区域', '仓储区域', 2),
('risk_point_category', '危化品区', '危化品区', 3),
('risk_point_category', '特种设备', '特种设备', 4),
('risk_point_category', '办公区域', '办公区域', 5),
('risk_point_category', '其他区域', '其他区域', 6),
-- 巡检结果
('inspection_result', '正常', '正常', 1),
('inspection_result', '异常', '异常', 2),
('inspection_result', '存在隐患', '存在隐患', 3),
-- 标化文档分类
('doc_category', '安全制度', '安全制度', 1),
('doc_category', '规范文件', '规范文件', 2),
('doc_category', '检查标准', '检查标准', 3),
('doc_category', '应急预案', '应急预案', 4),
-- 巡检频次
('inspection_frequency', '每日', '每日', 1),
('inspection_frequency', '每周', '每周', 2),
('inspection_frequency', '每月', '每月', 3);

-- 风险点
INSERT INTO risk_point (code, name, location, category, risk_level, qr_content, department_id, manager, description) VALUES
('RP001', '1号生产车间', '厂区A栋1层', '生产车间', '橙', 'RISK:RP001:1号生产车间', 2, '张三', '大型冲压、焊接设备集中区域'),
('RP002', '危化品仓库', '厂区C栋东侧', '危化品区', '红', 'RISK:RP002:危化品仓库', 3, '李四', '存放油漆、稀释剂等易燃化学品'),
('RP003', '配电房', '厂区B栋1层', '特种设备', '橙', 'RISK:RP003:配电房', 4, '赵六', '厂区总配电及各类开关柜'),
('RP004', '原料仓库', '厂区A栋西侧', '仓储区域', '黄', 'RISK:RP004:原料仓库', 2, '张三', '各类生产原料存放区域'),
('RP005', '办公楼', '厂区大门北侧', '办公区域', '蓝', 'RISK:RP005:办公楼', 5, '孙七', '行政办公综合楼');

-- 危险源
INSERT INTO danger_source (risk_point_id, name, source_type, risk_level, description, control_measures) VALUES
(1, '冲压机机械伤害', '机械设备', '橙', '冲压机作业存在机械伤害、物体打击风险', '定期检修设备, 作业时佩戴劳保用品, 设置防护装置'),
(1, '焊接作业火灾', '明火作业', '橙', '焊接作业产生明火, 存在火灾风险', '动火作业审批, 现场配备灭火器材, 清理周边可燃物'),
(2, '易燃液体储存', '危化品', '红', '油漆、稀释剂等易燃液体储存不当易引发火灾爆炸', '分类分区储存, 通风防爆, 严禁烟火, 定期巡检'),
(2, '危化品泄漏', '危化品', '橙', '化学品泄漏可能造成人员中毒及环境污染', '设置防泄漏托盘, 配备应急物资, 定期检查容器'),
(3, '电气设备老化', '电气设备', '橙', '配电柜线路老化易造成短路、触电', '定期检测绝缘, 及时更换老化线路, 持证上岗'),
(3, '触电风险', '电气设备', '红', '带电作业防护不当易造成触电事故', '严格执行停电挂牌制度, 使用绝缘工具'),
(4, '货物堆垛坍塌', '仓储作业', '黄', '堆垛过高、不稳易造成坍塌砸伤', '控制堆垛高度, 采用规范货架, 设置安全通道'),
(5, '楼梯湿滑摔倒', '环境因素', '蓝', '楼梯、走廊湿滑易造成人员摔倒', '保持地面干燥, 设置防滑垫, 及时清理积水');

-- 隐患示例
INSERT INTO hazard (hazard_no, title, description, hazard_type, risk_level, risk_point_id, danger_source_id, status, source, report_user_id, report_time) VALUES
('YH20260901001', '1号车间灭火器过期', '1号生产车间东侧2具干粉灭火器压力表指针处于红区, 已过期未更换', '消防安全', '一般', 1, 2, '待审核', '随手拍', 2, '2026-09-01 09:30:00'),
('YH20260902002', '危化品仓库通风风机故障', '危化品仓库南侧通风风机异响且转速明显下降, 存在可燃气体聚集风险', '危化品安全', '较大', 2, 3, '整改中', '巡检', 3, '2026-09-02 10:15:00'),
('YH20260905003', '配电房电缆沟盖板缺失', '配电房内2处电缆沟盖板缺失, 人员行走易绊倒且存在触电隐患', '电气安全', '一般', 3, 5, '待整改', 'AI识别', 4, '2026-09-05 14:20:00'),
('YH20260908004', '原料仓库堆垛超高', '原料仓库3号货架堆垛超过2米警示线, 存在坍塌风险', '环境隐患', '低', 4, 7, '待验收', '随手拍', 2, '2026-09-08 11:00:00'),
('YH20260910005', '办公楼应急照明故障', '办公楼3层走廊2盏应急照明灯不亮, 需及时更换', '消防安全', '低', 5, NULL, '已完成', '后台录入', 4, '2026-09-10 16:40:00'),
('YH20260912006', '车间疏散通道被占用', '1号车间西侧疏散通道堆放物料, 堵塞安全出口', '消防安全', '一般', 1, NULL, '待整改', '随手拍', 6, '2026-09-12 08:50:00'),
('YH20260915007', '焊机接地线破损', '1号车间3号焊机接地线绝缘层破损裸露, 存在触电风险', '电气安全', '较大', 1, 1, '待审核', '随手拍', 2, '2026-09-15 13:25:00'),
('YH20260916008', '危化品仓库温湿度记录缺失', '危化品仓库近一周温湿度记录未填写, 不符合规范要求', '危化品安全', '一般', 2, 3, '待整改', '巡检', 3, '2026-09-16 09:10:00');

-- 隐患处理记录
INSERT INTO hazard_process (hazard_id, action, user_id, remark) VALUES
(2, '上报', 3, '巡检中发现危化品仓库通风风机故障'),
(2, '审核', 4, '审核通过, 确认为较大隐患, 需尽快整改'),
(2, '分配', 4, '分配给赵六负责整改, 期限3天'),
(2, '整改', 6, '已更换风机皮带并检修, 待申请验收'),
(3, '上报', 4, 'AI识别辅助上报'),
(3, '审核', 4, '审核通过, 分配整改'),
(4, '上报', 2, '随手拍上报堆垛超高问题'),
(4, '审核', 4, '审核通过'),
(4, '分配', 2, '分配给张三整改'),
(4, '整改', 2, '已重新码放物料并加装警示标识'),
(4, '验收', 4, '验收通过, 隐患消除'),
(5, '上报', 4, '后台录入应急照明故障'),
(5, '审核', 4, '审核通过'),
(5, '分配', 6, '分配给赵六'),
(5, '整改', 6, '已更换故障灯具'),
(5, '验收', 4, '验收合格');

-- 巡检任务
INSERT INTO inspection_task (task_no, title, risk_point_id, frequency, assignee_id, plan_time, deadline, status, created_by) VALUES
('XJ20260917001', '1号车间每日巡检', 1, '每日', 3, '2026-09-17 09:00:00', '2026-09-17 12:00:00', '待巡检', 4),
('XJ20260917002', '危化品仓库每日巡检', 2, '每日', 3, '2026-09-17 09:30:00', '2026-09-17 12:00:00', '待巡检', 4),
('XJ20260916003', '配电房每周巡检', 3, '每周', 6, '2026-09-16 10:00:00', '2026-09-16 18:00:00', '已巡检', 4),
('XJ20260910004', '原料仓库每周巡检', 4, '每周', 6, '2026-09-10 10:00:00', '2026-09-10 18:00:00', '已巡检', 4);

-- 巡检记录
INSERT INTO inspection_record (task_id, risk_point_id, inspector_id, inspect_time, check_result, description, qr_content) VALUES
(3, 3, 6, '2026-09-16 14:20:00', '正常', '配电房运行正常, 无异常情况', 'RISK:RP003:配电房'),
(4, 4, 6, '2026-09-10 15:00:00', '存在隐患', '3号货架堆垛超高, 已上报整改', 'RISK:RP004:原料仓库'),
(2, 2, 3, '2026-09-16 09:10:00', '存在隐患', '温湿度记录缺失, 已上报', 'RISK:RP002:危化品仓库');

-- AI识别记录
INSERT INTO ai_record (image_path, hazard_type, risk_level, description, suggestion, confidence, status, user_id, hazard_id) VALUES
('/static/ai/demo_001.jpg', '电气安全', '一般', '配电房电缆沟盖板缺失, 存在人员绊倒及触电风险', '及时补齐盖板并设置警示标识', 92, '已转为隐患', 4, 3),
('/static/ai/demo_002.jpg', '消防安全', '一般', '车间灭火器压力不足, 存在消防应急风险', '更换或充装灭火器, 定期检查压力', 88, '待处理', 2, NULL);

-- 标化文档示例
INSERT INTO sys_doc (title, category, file_path, file_name, file_size, file_type, publisher_id) VALUES
('安全生产责任制度', '安全制度', '/static/docs/安全生产责任制度.docx', '安全生产责任制度.docx', 24576, 'docx', 1),
('隐患排查治理管理办法', '安全制度', '/static/docs/隐患排查治理管理办法.docx', '隐患排查治理管理办法.docx', 31200, 'docx', 1),
('安全检查标准手册', '检查标准', '/static/docs/安全检查标准手册.pdf', '安全检查标准手册.pdf', 102400, 'pdf', 1),
('生产安全事故应急预案', '应急预案', '/static/docs/生产安全事故应急预案.docx', '生产安全事故应急预案.docx', 45600, 'docx', 1);
