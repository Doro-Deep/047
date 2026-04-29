"""测试 PackageStatus 枚举的问题"""
from core import PackageStatus, PackageDetail
from package_manager import get_package_manager

pkg_manager = get_package_manager()

# 获取包详情
detail_result = pkg_manager.get_package_detail('requests')

if detail_result.is_success and detail_result.data:
    detail = detail_result.data
    
    print(f'type(detail.status): {type(detail.status)}')
    print(f'detail.status: {detail.status}')
    
    if hasattr(detail.status, 'value'):
        print(f'detail.status.value: {detail.status.value}')
    else:
        print(f'detail.status (no value attr): {detail.status}')
    
    print(f'PackageStatus.INSTALLED: {PackageStatus.INSTALLED}')
    print(f'PackageStatus.INSTALLED.value: {PackageStatus.INSTALLED.value}')
    
    print(f'PackageStatus.OUTDATED: {PackageStatus.OUTDATED}')
    print(f'PackageStatus.OUTDATED.value: {PackageStatus.OUTDATED.value}')
    
    print(f'detail.status == PackageStatus.INSTALLED: {detail.status == PackageStatus.INSTALLED}')
    print(f'detail.status == PackageStatus.OUTDATED: {detail.status == PackageStatus.OUTDATED}')
    
    print(f'detail.status is PackageStatus.INSTALLED: {detail.status is PackageStatus.INSTALLED}')
    print(f'detail.status is PackageStatus.OUTDATED: {detail.status is PackageStatus.OUTDATED}')
    
    # 检查 id
    print(f'id(detail.status): {id(detail.status)}')
    print(f'id(PackageStatus.INSTALLED): {id(PackageStatus.INSTALLED)}')
    print(f'id(PackageStatus.OUTDATED): {id(PackageStatus.OUTDATED)}')
    
    # 检查 to_display_dict
    display_dict = detail.to_display_dict()
    print(f'\nto_display_dict():')
    for k, v in display_dict.items():
        print(f'  {k}: {v}')
