#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 日志和回滚模块
功能：
- 记录安装、卸载、升级等操作日志
- 支持操作回滚机制
- 日志文件管理
- 操作历史记录
"""

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, asdict
from enum import Enum


class OperationType(Enum):
    """操作类型枚举"""
    INSTALL = "install"
    UNINSTALL = "uninstall"
    UPGRADE = "upgrade"
    DOWNGRADE = "downgrade"
    CONFIG_CHANGE = "config_change"


class OperationStatus(Enum):
    """操作状态枚举"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class OperationRecord:
    """操作记录数据类"""
    id: str                    # 操作唯一ID
    type: str                  # 操作类型 (install/uninstall/upgrade等)
    package_name: str          # 包名
    version: str               # 版本
    timestamp: str             # 时间戳
    status: str                # 状态
    details: Dict[str, Any]    # 详细信息
    rollback_info: Optional[Dict[str, Any]] = None  # 回滚所需信息
    error_message: Optional[str] = None              # 错误信息


class PackageLogger:
    """包管理器日志类"""
    
    def __init__(self, log_dir: str):
        """
        初始化日志管理器
        
        Args:
            log_dir: 日志目录路径
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # 操作日志文件
        self.operations_log = self.log_dir / "operations.json"
        
        # 主日志文件（文本格式，可读）
        self.main_log = self.log_dir / "spm.log"
        
        # 备份目录（用于回滚）
        self.backup_dir = self.log_dir / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        
        # 加载已存在的操作记录
        self.operations: List[OperationRecord] = self._load_operations()
    
    def _load_operations(self) -> List[OperationRecord]:
        """
        从文件加载操作记录
        
        Returns:
            List[OperationRecord]: 操作记录列表
        """
        if not self.operations_log.exists():
            return []
        
        try:
            with open(self.operations_log, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return [OperationRecord(**record) for record in data]
        except (json.JSONDecodeError, IOError, TypeError):
            return []
    
    def _save_operations(self) -> bool:
        """
        保存操作记录到文件
        
        Returns:
            bool: 是否保存成功
        """
        try:
            with open(self.operations_log, 'w', encoding='utf-8') as f:
                json.dump(
                    [asrecord(record) for record in self.operations],
                    f,
                    indent=2,
                    ensure_ascii=False
                )
            return True
        except IOError:
            return False
    
    def _write_text_log(self, message: str, level: str = "INFO"):
        """
        写入文本日志文件
        
        Args:
            message: 日志消息
            level: 日志级别 (INFO, WARNING, ERROR, DEBUG)
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_line = f"[{timestamp}] [{level}] {message}\n"
        
        try:
            with open(self.main_log, 'a', encoding='utf-8') as f:
                f.write(log_line)
        except IOError:
            pass  # 静默失败，不影响主流程
    
    def create_operation(
        self,
        op_type: OperationType,
        package_name: str,
        version: str,
        details: Optional[Dict[str, Any]] = None
    ) -> OperationRecord:
        """
        创建新的操作记录
        
        Args:
            op_type: 操作类型
            package_name: 包名
            version: 版本
            details: 详细信息
            
        Returns:
            OperationRecord: 操作记录对象
        """
        record = OperationRecord(
            id=str(uuid.uuid4()),
            type=op_type.value,
            package_name=package_name,
            version=version,
            timestamp=datetime.now().isoformat(),
            status=OperationStatus.PENDING.value,
            details=details or {}
        )
        
        self.operations.append(record)
        self._save_operations()
        
        self._write_text_log(
            f"Started {op_type.value} operation for {package_name}=={version}",
            "INFO"
        )
        
        return record
    
    def update_operation_status(
        self,
        record_id: str,
        status: OperationStatus,
        error_message: Optional[str] = None,
        rollback_info: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        更新操作记录状态
        
        Args:
            record_id: 操作记录ID
            status: 新状态
            error_message: 错误信息（如果有）
            rollback_info: 回滚信息（如果有）
            
        Returns:
            bool: 是否更新成功
        """
        for record in self.operations:
            if record.id == record_id:
                record.status = status.value
                if error_message:
                    record.error_message = error_message
                if rollback_info:
                    record.rollback_info = rollback_info
                
                self._save_operations()
                
                log_level = "INFO" if status in [OperationStatus.COMPLETED, OperationStatus.IN_PROGRESS] else "ERROR"
                self._write_text_log(
                    f"Operation {record_id} ({record.type}) status: {status.value}",
                    log_level
                )
                
                return True
        
        return False
    
    def backup_package(self, package_dir: str, record_id: str) -> Optional[str]:
        """
        备份已安装的包（用于回滚）
        
        Args:
            package_dir: 包安装目录路径
            record_id: 操作记录ID
            
        Returns:
            Optional[str]: 备份目录路径，失败返回 None
        """
        package_path = Path(package_dir)
        if not package_path.exists():
            return None
        
        # 创建备份目录
        backup_subdir = self.backup_dir / record_id
        backup_subdir.mkdir(parents=True, exist_ok=True)
        
        try:
            # 复制整个包目录到备份目录
            dest = backup_subdir / package_path.name
            if dest.exists():
                if dest.is_dir():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
            
            shutil.copytree(package_path, dest)
            
            self._write_text_log(
                f"Backed up package from {package_dir} to {dest}",
                "DEBUG"
            )
            
            return str(dest)
        except Exception as e:
            self._write_text_log(
                f"Failed to backup package: {str(e)}",
                "ERROR"
            )
            return None
    
    def restore_backup(self, record_id: str, target_dir: str) -> bool:
        """
        从备份恢复包
        
        Args:
            record_id: 操作记录ID
            target_dir: 目标恢复目录
            
        Returns:
            bool: 是否恢复成功
        """
        backup_subdir = self.backup_dir / record_id
        
        if not backup_subdir.exists():
            self._write_text_log(
                f"No backup found for operation {record_id}",
                "WARNING"
            )
            return False
        
        try:
            # 获取备份的包目录
            backup_items = list(backup_subdir.iterdir())
            if not backup_items:
                return False
            
            # 应该只有一个备份目录
            backup_source = backup_items[0]
            target_path = Path(target_dir)
            
            # 清理目标目录
            if target_path.exists():
                if target_path.is_dir():
                    shutil.rmtree(target_path)
                else:
                    target_path.unlink()
            
            # 复制备份到目标
            shutil.copytree(backup_source, target_path)
            
            self._write_text_log(
                f"Restored backup from {backup_source} to {target_dir}",
                "INFO"
            )
            
            return True
        except Exception as e:
            self._write_text_log(
                f"Failed to restore backup: {str(e)}",
                "ERROR"
            )
            return False
    
    def cleanup_backup(self, record_id: str) -> bool:
        """
        清理指定操作的备份
        
        Args:
            record_id: 操作记录ID
            
        Returns:
            bool: 是否清理成功
        """
        backup_subdir = self.backup_dir / record_id
        
        if backup_subdir.exists():
            try:
                shutil.rmtree(backup_subdir)
                self._write_text_log(
                    f"Cleaned up backup for operation {record_id}",
                    "DEBUG"
                )
                return True
            except Exception:
                return False
        
        return True
    
    def get_operation_history(
        self,
        package_name: Optional[str] = None,
        op_type: Optional[OperationType] = None,
        limit: int = 100
    ) -> List[OperationRecord]:
        """
        获取操作历史记录
        
        Args:
            package_name: 按包名过滤（可选）
            op_type: 按操作类型过滤（可选）
            limit: 返回记录数量限制
            
        Returns:
            List[OperationRecord]: 操作记录列表
        """
        results = self.operations
        
        # 按包名过滤
        if package_name:
            results = [r for r in results if r.package_name == package_name]
        
        # 按操作类型过滤
        if op_type:
            results = [r for r in results if r.type == op_type.value]
        
        # 按时间倒序排列并限制数量
        results = sorted(
            results,
            key=lambda r: r.timestamp,
            reverse=True
        )
        
        return results[:limit]
    
    def get_last_operation(self, package_name: Optional[str] = None) -> Optional[OperationRecord]:
        """
        获取最近的操作记录
        
        Args:
            package_name: 指定包名（可选）
            
        Returns:
            Optional[OperationRecord]: 操作记录或 None
        """
        history = self.get_operation_history(package_name=package_name, limit=1)
        return history[0] if history else None
    
    def log_error(self, message: str, exception: Optional[Exception] = None):
        """
        记录错误日志
        
        Args:
            message: 错误消息
            exception: 异常对象（可选）
        """
        full_message = message
        if exception:
            full_message = f"{message}: {str(exception)}"
        
        self._write_text_log(full_message, "ERROR")
    
    def log_info(self, message: str):
        """
        记录信息日志
        
        Args:
            message: 消息内容
        """
        self._write_text_log(message, "INFO")
    
    def log_warning(self, message: str):
        """
        记录警告日志
        
        Args:
            message: 警告消息
        """
        self._write_text_log(message, "WARNING")


# 辅助函数：将 dataclass 转换为字典
def asrecord(record: OperationRecord) -> Dict[str, Any]:
    """
    将 OperationRecord 转换为可序列化的字典
    
    Args:
        record: 操作记录对象
        
    Returns:
        Dict[str, Any]: 序列化后的字典
    """
    result = asdict(record)
    # 确保所有可选字段正确处理
    if result["rollback_info"] is None:
        del result["rollback_info"]
    if result["error_message"] is None:
        del result["error_message"]
    return result
