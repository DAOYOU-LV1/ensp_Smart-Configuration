export const meta = {
  name: 'fix-backup-display',
  description: '修复备份功能和配置查看页面显示',
  phases: [
    { title: '分析备份问题', detail: '检查备份文件内容是否正确' },
    { title: '修复备份功能', detail: '确保备份的是设备运行配置' },
    { title: '修复配置查看页面', detail: '按设备分组显示备份配置' }
  ]
}

// 第一阶段：分析备份问题
phase('分析备份问题')

const backupAnalysis = await agent('分析备份功能问题', {
  label: '分析备份服务',
  prompt: '请检查 E:\\Project\\python-project\\network_project\\net_device_manager\\services\\backup_service.py 和 main.py 中的备份相关代码。分析：\n1. 备份时获取的是什么内容？是 save 命令的输出还是 display current-configuration 的输出？\n2. 备份文件的格式是什么？\n3. 为什么备份文件内容是 save 命令的输出而不是设备配置？'
})

// 第二阶段：修复备份功能
phase('修复备份功能')

const fixBackup = await agent('修复备份功能', {
  label: '修复备份服务',
  prompt: '请修改 E:\\Project\\python-project\\network_project\\net_device_manager\\main.py 中的备份相关代码。要求：\n1. 在创建备份时，应该获取设备的运行配置（display current-configuration），而不是 save 命令的输出\n2. 检查 api_create_backup 路由，确保调用的是 get_config() 而不是 save_config()\n3. 确保备份文件内容是设备的实际配置'
})

// 第三阶段：修复配置查看页面
phase('修复配置查看页面')

const fixDisplay = await agent('修复配置查看页面', {
  label: '修复前端显示',
  prompt: '请修改 E:\\Project\\python-project\\network_project\\net_device_manager\\templates\\index.html 和 static\\js\\app.js 中的配置查看页面代码。要求：\n1. 配置查看页面应该按设备分组显示备份\n2. 每个设备的备份列表应该清晰显示\n3. 选择备份后应该显示设备的实际配置内容\n4. 检查 loadBackupSelect 和 viewConfig 函数的实现'
})

return {
  analysis: backupAnalysis,
  fixBackup: fixBackup,
  fixDisplay: fixDisplay
}