"""下载者反馈回流(T-012.19):界面默认开启(opt-out),用户取消勾选即不生成记录。

只含算命结构化信息(类别/卦象/动爻/体用/档位/反馈),不含问题原文、
姓名、联系方式、设备标识、IP。回流靠用户手动提交(GitHub Issue 模板
或导出文件),程序不做任何隐蔽上传。详见《数据与免责说明.md》。
"""
import hashlib
import json

ALLOWED_FEEDBACK = ("准", "不准", "已应验", "未应验", "说不清")
ALLOWED_RATING = ("好", "一般", "不好")
FIELDS = ("category", "coin_hexagram", "plum_hexagram", "relation",
          "band", "score", "moving", "feedback")


def _clean_comment(comment):
    """一句话评价脱敏:截断80字,抹掉长数字串(电话/证件号等)。"""
    import re
    text = re.sub(r"\d{6,}", "***", str(comment or "").strip())[:80]
    return text


def build_share_record(features, feedback, rating=None, comment=""):
    """白名单字段组装回流记录;features 多余字段一律丢弃。"""
    if feedback not in ALLOWED_FEEDBACK:
        raise ValueError("反馈值不合法")
    rec = {k: features.get(k) for k in FIELDS if k != "feedback"}
    rec["feedback"] = feedback
    if rating is not None:
        if rating not in ALLOWED_RATING:
            raise ValueError("整体评价不合法")
        rec["rating"] = rating
    cleaned = _clean_comment(comment)
    if cleaned:
        rec["comment"] = cleaned
    rec["schema"] = "qidizhe-feedback/1"
    # 内容指纹仅供去重,不含任何身份信息
    rec["fingerprint"] = hashlib.sha256(
        json.dumps(rec, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    return rec
