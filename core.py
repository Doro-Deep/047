#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简易命令行包管理器 - 核心模块
功能：
- 定义统一的 Result 结果类
- 定义标准数据结构
- 统一的错误类型定义
- 解耦各模块之间的依赖

这个模块的设计目标：
1. 所有公共方法返回统一的 Result 对象
2. 使用类型化的数据结构替代松散的字典
3. 定义清晰的错误类型层次
4. 降低模块间的耦合度
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    List,
    Optional,
    TypeVar,
    Union,
    Tuple
)


# ==================== 泛型类型变量 ====================

T = TypeVar('T')  # 成功时返回的数据类型
E = TypeVar('E')  # 错误时的错误信息类型


# ==================== 错误类型定义 ====================

class ErrorCode(Enum):
    """错误码枚举"""
    
    # 通用错误
    UNKNOWN_ERROR = "UNKNOWN_ERROR"
    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    NOT_FOUND = "NOT_FOUND"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    
    # 包管理相关错误
    PACKAGE_NOT_FOUND = "PACKAGE_NOT_FOUND"
    PACKAGE_ALREADY_INSTALLED = "PACKAGE_ALREADY_INSTALLED"
    PACKAGE_NOT_INSTALLED = "PACKAGE_NOT_INSTALLED"
    VERSION_NOT_FOUND = "VERSION_NOT_FOUND"
    VERSION_CONFLICT = "VERSION_CONFLICT"
    
    # 依赖解析相关错误
    DEPENDENCY_RESOLUTION_FAILED = "DEPENDENCY_RESOLUTION_FAILED"
    CIRCULAR_DEPENDENCY = "CIRCULAR_DEPENDENCY"
    UNSATISFIABLE_CONSTRAINTS = "UNSATISFIABLE_CONSTRAINTS"
    
    # 仓库相关错误
    REPOSITORY_NOT_FOUND = "REPOSITORY_NOT_FOUND"
    REPOSITORY_ERROR = "REPOSITORY_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    
    # 配置相关错误
    CONFIG_ERROR = "CONFIG_ERROR"
    INVALID_CONFIG = "INVALID_CONFIG"
    
    # 操作相关错误
    INSTALLATION_FAILED = "INSTALLATION_FAILED"
    UNINSTALLATION_FAILED = "UNINSTALLATION_FAILED"
    UPGRADE_FAILED = "UPGRADE_FAILED"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"
    
    # 文件系统相关错误
    IO_ERROR = "IO_ERROR"
    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    DIRECTORY_NOT_FOUND = "DIRECTORY_NOT_FOUND"


@dataclass
class ErrorInfo:
    """错误信息类"""
    
    code: ErrorCode                    # 错误码
    message: str                       # 错误消息
    details: Dict[str, Any] = field(default_factory=dict)  # 详细信息
    cause: Optional[Exception] = None  # 原始异常（如果有）
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {
            "code": self.code.value,
            "message": self.message,
            "details": self.details
        }
        if self.cause:
            result["cause"] = str(self.cause)
        return result
    
    def __str__(self) -> str:
        return f"[{self.code.value}] {self.message}"


class SPMException(Exception):
    """SPM 基础异常类"""
    
    def __init__(self, error_info: ErrorInfo):
        self.error_info = error_info
        super().__init__(str(error_info))


class PackageException(SPMException):
    """包相关异常"""
    pass


class DependencyException(SPMException):
    """依赖解析异常"""
    pass


class RepositoryException(SPMException):
    """仓库相关异常"""
    pass


class ConfigException(SPMException):
    """配置相关异常"""
    pass


# ==================== 统一结果类 ====================

@dataclass
class Result(Generic[T]):
    """
    统一结果类
    
    设计原则：
    1. 所有公共方法返回 Result 对象
    2. 调用方通过 is_success/is_failure 判断结果
    3. 成功时通过 data 获取数据，失败时通过 error 获取错误信息
    4. 提供统一的错误处理模式
    """
    
    _success: bool
    _data: Optional[T]
    _error: Optional[ErrorInfo]
    _metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def success(cls, data: Optional[T] = None, **metadata) -> 'Result[T]':
        """
        创建成功结果
        
        Args:
            data: 成功时返回的数据
            **metadata: 附加元数据
            
        Returns:
            Result[T]: 成功结果对象
        """
        return cls(
            _success=True,
            _data=data,
            _error=None,
            _metadata=metadata
        )
    
    @classmethod
    def failure(
        cls,
        code: ErrorCode,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
        **metadata
    ) -> 'Result[T]':
        """
        创建失败结果
        
        Args:
            code: 错误码
            message: 错误消息
            details: 详细信息
            cause: 原始异常
            **metadata: 附加元数据
            
        Returns:
            Result[T]: 失败结果对象
        """
        error = ErrorInfo(
            code=code,
            message=message,
            details=details or {},
            cause=cause
        )
        return cls(
            _success=False,
            _data=None,
            _error=error,
            _metadata=metadata
        )
    
    @classmethod
    def from_exception(
        cls,
        exception: Exception,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None
    ) -> 'Result[T]':
        """
        从异常创建失败结果
        
        Args:
            exception: 原始异常
            code: 错误码（可选，根据异常类型推断）
            message: 错误消息（可选，默认使用异常消息）
            
        Returns:
            Result[T]: 失败结果对象
        """
        # 根据异常类型推断错误码
        if code is None:
            if isinstance(exception, SPMException):
                code = exception.error_info.code
            elif isinstance(exception, (IOError, OSError)):
                code = ErrorCode.IO_ERROR
            elif isinstance(exception, ValueError):
                code = ErrorCode.INVALID_ARGUMENT
            elif isinstance(exception, FileNotFoundError):
                code = ErrorCode.FILE_NOT_FOUND
            else:
                code = ErrorCode.UNKNOWN_ERROR
        
        # 使用异常消息
        if message is None:
            message = str(exception)
        
        return cls.failure(
            code=code,
            message=message,
            cause=exception
        )
    
    @property
    def is_success(self) -> bool:
        """是否成功"""
        return self._success
    
    @property
    def is_failure(self) -> bool:
        """是否失败"""
        return not self._success
    
    @property
    def data(self) -> Optional[T]:
        """成功时的数据"""
        return self._data
    
    @property
    def error(self) -> Optional[ErrorInfo]:
        """失败时的错误信息"""
        return self._error
    
    @property
    def metadata(self) -> Dict[str, Any]:
        """附加元数据"""
        return self._metadata.copy()
    
    def get_or_raise(self) -> T:
        """
        获取数据，如果失败则抛出异常
        
        Returns:
            T: 成功时的数据
            
        Raises:
            SPMException: 如果结果是失败的
        """
        if self.is_failure:
            assert self._error is not None
            raise SPMException(self._error)
        assert self._data is not None
        return self._data
    
    def get_or_default(self, default: T) -> T:
        """
        获取数据，如果失败则返回默认值
        
        Args:
            default: 默认值
            
        Returns:
            T: 数据或默认值
        """
        if self.is_success and self._data is not None:
            return self._data
        return default
    
    def on_success(self, callback: Callable[[T], Any]) -> 'Result[T]':
        """
        如果成功，执行回调
        
        Args:
            callback: 回调函数，接收数据作为参数
            
        Returns:
            Result[T]: 返回自身以支持链式调用
        """
        if self.is_success and self._data is not None:
            callback(self._data)
        return self
    
    def on_failure(self, callback: Callable[[ErrorInfo], Any]) -> 'Result[T]':
        """
        如果失败，执行回调
        
        Args:
            callback: 回调函数，接收错误信息作为参数
            
        Returns:
            Result[T]: 返回自身以支持链式调用
        """
        if self.is_failure and self._error is not None:
            callback(self._error)
        return self
    
    def map(self, mapper: Callable[[T], Any]) -> 'Result[Any]':
        """
        转换成功时的数据
        
        Args:
            mapper: 转换函数
            
        Returns:
            Result[Any]: 转换后的结果
        """
        if self.is_success:
            if self._data is not None:
                new_data = mapper(self._data)
                return Result.success(new_data, **self._metadata)
            return Result.success(None, **self._metadata)
        return self  # type: ignore
    
    def __str__(self) -> str:
        if self.is_success:
            return f"Result(success=True, data={self._data})"
        return f"Result(success=False, error={self._error})"
    
    def __bool__(self) -> bool:
        """在布尔上下文中使用时，成功返回 True"""
        return self.is_success


# ==================== 标准数据结构定义 ====================

class PackageStatus(Enum):
    """包状态枚举"""
    NOT_INSTALLED = "not_installed"
    INSTALLED = "installed"
    OUTDATED = "outdated"


@dataclass
class PackageDetail:
    """
    包详情数据结构
    
    替代原来松散的字典返回值，提供：
    1. 类型安全
    2. 自动完成支持
    3. 清晰的结构定义
    """
    
    # 基本信息
    name: str
    latest_version: str
    description: str = ""
    author: str = ""
    license: str = ""
    
    # 安装状态相关
    status: PackageStatus = PackageStatus.NOT_INSTALLED
    installed_version: Optional[str] = None
    install_time: Optional[str] = None
    location: Optional[str] = None
    
    # 依赖关系
    dependencies: List[str] = field(default_factory=list)
    required_by: List[str] = field(default_factory=list)
    
    # 原始元数据（用于扩展）
    raw_metadata: Dict[str, Any] = field(default_factory=dict)
    
    def is_installed(self) -> bool:
        """是否已安装"""
        return self.status in (PackageStatus.INSTALLED, PackageStatus.OUTDATED)
    
    def is_outdated(self) -> bool:
        """是否有更新版本"""
        return self.status == PackageStatus.OUTDATED
    
    def to_display_dict(self) -> Dict[str, Any]:
        """
        转换为显示用的字典（用于 CLI 输出）
        
        Returns:
            Dict[str, Any]: 包含所有显示字段的字典
        """
        result: Dict[str, Any] = {
            "name": self.name,
            "latest_version": self.latest_version,
            "description": self.description,
            "author": self.author,
            "license": self.license,
            "installed": self.is_installed(),
            "dependencies": self.dependencies,
            "required_by": self.required_by
        }
        
        if self.is_installed():
            result.update({
                "status": "Installed" if self.status == PackageStatus.INSTALLED else "Outdated",
                "installed_version": self.installed_version or "",
                "install_time": self.install_time or "",
                "location": self.location or "",
                "outdated": self.is_outdated()
            })
        else:
            result["status"] = "Not installed"
        
        return result


@dataclass
class OperationResult:
    """
    操作结果数据结构
    
    用于安装、卸载、升级等操作的统一返回值
    """
    
    # 操作基本信息
    success: bool
    operation_type: str  # install, uninstall, upgrade, rollback
    message: str
    
    # 包相关信息
    package_name: Optional[str] = None
    package_version: Optional[str] = None
    affected_packages: List[str] = field(default_factory=list)
    
    # 操作记录ID（用于回滚）
    operation_id: Optional[str] = None
    
    # 详细信息
    details: Dict[str, Any] = field(default_factory=dict)
    
    # 错误信息（如果失败）
    error_code: Optional[ErrorCode] = None
    error_details: Optional[ErrorInfo] = None
    
    def to_tuple(self) -> Tuple[bool, str, Optional[str]]:
        """
        转换为旧格式的元组（兼容旧代码）
        
        Returns:
            Tuple[bool, str, Optional[str]]: (成功, 消息, 操作ID)
        """
        return (self.success, self.message, self.operation_id)


@dataclass
class RepositoryInfo:
    """
    仓库信息数据结构
    """
    
    name: str
    url: str
    api_url: Optional[str] = None
    search_url: Optional[str] = None
    is_active: bool = False
    type: str = "pypi"


@dataclass
class ConfigSummary:
    """
    配置摘要数据结构
    
    用于解耦配置模块和调用方
    """
    
    config_directory: str
    install_directory: str
    cache_directory: str
    log_directory: str
    current_repository: str
    repositories: List[RepositoryInfo]
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "config_directory": self.config_directory,
            "install_directory": self.install_directory,
            "cache_directory": self.cache_directory,
            "log_directory": self.log_directory,
            "current_repository": self.current_repository,
            "repositories": [
                {
                    "name": r.name,
                    "url": r.url,
                    "is_active": r.is_active
                }
                for r in self.repositories
            ]
        }


# ==================== 适配器和工厂函数 ====================

def result_from_old_tuple(
    old_result: Tuple[bool, str, Optional[Any]],
    operation_type: str = "unknown"
) -> Result[OperationResult]:
    """
    将旧格式的元组返回值转换为新的 Result 对象
    
    用于兼容旧代码
    
    Args:
        old_result: 旧格式的元组 (success, message, operation_record/None)
        operation_type: 操作类型
        
    Returns:
        Result[OperationResult]: 新的结果对象
    """
    success, message, record = old_result
    
    operation_id = None
    package_name = None
    package_version = None
    
    # 尝试从操作记录提取信息
    if record is not None:
        if hasattr(record, 'id'):
            operation_id = record.id
        if hasattr(record, 'package_name'):
            package_name = record.package_name
        if hasattr(record, 'version'):
            package_version = record.version
    
    op_result = OperationResult(
        success=success,
        operation_type=operation_type,
        message=message,
        package_name=package_name,
        package_version=package_version,
        operation_id=operation_id
    )
    
    if success:
        return Result.success(op_result)
    else:
        return Result.failure(
            code=ErrorCode.UNKNOWN_ERROR,
            message=message,
            details={"operation_type": operation_type}
        )


# ==================== 便捷函数 ====================

def ok(data: Optional[T] = None, **kwargs) -> Result[T]:
    """创建成功结果的便捷函数"""
    return Result.success(data, **kwargs)


def fail(code: ErrorCode, message: str, **kwargs) -> Result[Any]:
    """创建失败结果的便捷函数"""
    return Result.failure(code, message, **kwargs)


def wrap_exception(
    exception: Exception,
    fallback_code: ErrorCode = ErrorCode.UNKNOWN_ERROR
) -> Result[Any]:
    """包装异常为结果对象的便捷函数"""
    return Result.from_exception(exception, fallback_code)
