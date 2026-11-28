# Quote Delivery Desk · 采购报价复核

[查看服务与样单](https://dukeandbaron.github.io/quote-delivery-desk/) · [提交脱敏询价](https://github.com/dukeandBaron/quote-delivery-desk/issues/new?template=quote.yml) · [查看复核输出](docs/sample.json)

给一份询价表和一份人民币商品目录，按 SKU 与单位精确匹配，逐行核对数量与目录价。交付保留每条询价的处理结果、对应目录记录号、金额或需要人工确认的原因。对外询价通过 GitHub Issue，外部机会通过 ClawHunt 公开接口按需查询。

## 买家如何使用

1. 浏览[虚构样例](examples/)。四条询价中，两条可按目录复算为 74.00 和 256.00 元，两条因货号缺失、单位冲突待确认。匹配小计为 330.00 元。
2. 在询价表中填写规模、目标、期望日期及验收条件。GitHub Issue 公开可见，请用虚构例子，商业原表、真实姓名与联系方式留待另行交接。
3. 双方先用少量样本确认可行性，再约定价格、交期和验收人。此项目提供服务入口和公开工具，提交 Issue 不产生订单或支付。

## 在本地运行

Python 3.10+，标准库。Windows 建议在 UTF-8 终端运行。以下命令均从仓库根目录执行。

```sh
python -X utf8 desk.py review examples/request.csv examples/catalog.csv --out artifacts/demo.json
python -X utf8 desk.py inbox --source github
python -X utf8 desk.py inbox --source clawhunt --keyword 采购 --pages 2
python -X utf8 -m unittest discover -s tests -v
```

**输入与计价。** UTF-8 CSV，支持 BOM。询价列为 `sku,unit,quantity`，目录列为 `sku,unit,unit_price_cny`。按正整数数量、最多两位小数的非负单价计算，输出以十进制字符串保留到分。记录号从表头后的第一条数据起算。工具不猜测包装换算、含税口径或汇率；请在冻结目录前与买方确认。已存在的输出文件会阻止写入。客户材料和导出请放到已被 Git 忽略的 `artifacts/`。

**渠道与人工筛选。** GitHub 读取本仓库打开的询价 Issue，表单保留来源渠道。ClawHunt 仅读取公开的竞标中记录，支持指定关键词，返回命中词、所在字段、发单方 ID、价格最小单位、资金标记与原单链接。每页 30 条，默认一页。正文提及可能只是背景描述。需打开原单核对买方、同一批次、预算、交付权利、成本及验收条件。无匹配和请求失败分别报告。两条渠道均由操作者按需读取。

默认使用匿名 HTTPS。若本机与 GitHub 的连接中断，工具会尝试已安装的 `gh`，用其现有登录状态只读本公开仓库的 Issues。ClawHunt 不使用 GitHub 凭据。

**记录履约。** 使用外部线索编号或 GitHub 编号关联本地账本。将下例编号及依据替换为真实发生的记录。到账金额单位为人民币分。工具核对事件顺序，依据、客户验收和银行流水由操作者核实。

```sh
python desk.py record gh-42 inquiry --evidence "公开询价 #42"
python desk.py record gh-42 scoped --evidence "买方确认范围单 v1"
python desk.py record gh-42 delivered --evidence "交付文件摘要或交接凭证"
python desk.py record gh-42 accepted --evidence "买方确认邮件的本地编号"
python desk.py record gh-42 paid --received-cents 10000 --evidence "已核对的到账凭证本地编号"
python desk.py ledger --ref gh-42
```

账本默认保存为本地 `artifacts/orders.sqlite3`，可用 `--db` 指定其他文件。不要向仓库提交真实客户文件、报价记录或收款凭证。GitHub 用于接收公开概况；在第三方市场发现的任务按原平台规则沟通与履约。
