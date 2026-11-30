/* =============================================================================
   LIVEFLOW Quant Studio · content/survey_copy.js
   量表商家可读文案（Round4 v1.0.0）· 由 work/product_content/round4_build_survey_copy.js 生成
   -----------------------------------------------------------------------------
   唯一结构源：`deliverables/product/app/web/js/content/survey/survey_schema.json`
   （product-survey 维护；本文件按 question id / option value 对齐并补充「示例 + 错误提示 + 评审意见」）
   使用：
     SURVEY_COPY.getQuestion('m1_product') / getOption('m1_product','library') / getModule('M1')
     SURVEY_COPY.validateAgainst(schema)   // 结构源更新后自检覆盖
     SURVEY_COPY.audit()                   // 术语/合规/长度自查
   导出：window.SURVEY_COPY（node require 兼容）。
   ========================================================================== */
(function (root, factory) {
  'use strict';
  var api = factory(root);
  root.SURVEY_COPY = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : globalThis, function (root) {
  'use strict';
  var VERSION = '1.0.0';
  var DATA = {
  "schemaVersion": "1.0.0",
  "source": "deliverables/product/app/web/js/content/survey/survey_schema.json",
  "limits": {
    "max_screens": 14,
    "max_questions": 14,
    "max_base_questions": 8,
    "max_follow_ups": 6,
    "max_follow_ups_per_module": 2,
    "max_depth": 2,
    "max_llm_clarify": 1,
    "estimated_minutes": [
      2,
      3
    ],
    "max_text_length": 200,
    "max_option_select": 5,
    "base_modules": [
      "M1",
      "M2",
      "M3",
      "M4",
      "M5",
      "M6",
      "M7",
      "M8"
    ],
    "llm_clarify_counts_toward_followups": true,
    "llm_clarify_counts_toward_screens": true
  },
  "modules": {
    "M1": {
      "id": "M1",
      "key": "product",
      "order": 1,
      "title": "主推产品",
      "stepLabel": "主推产品",
      "intro": "先定这次推什么，后面的人群、卖点和拍摄动作才有落点。",
      "why": "产品类型决定人群、卖点和演示动作怎么推荐。",
      "baseQuestionId": "m1_product",
      "questionIds": [
        "m1_product",
        "m1_pick_product",
        "m1_spec",
        "m1_custom_category",
        "m1_custom_price",
        "m1_update_note"
      ]
    },
    "M2": {
      "id": "M2",
      "key": "audience",
      "order": 2,
      "title": "目标人群",
      "stepLabel": "目标人群",
      "intro": "想清楚“目标顾客是谁”，第一句话才写得准。",
      "why": "人群决定钩子说什么、举什么例子。",
      "baseQuestionId": "m2_audience",
      "questionIds": [
        "m2_audience",
        "m2_persona",
        "m2_problem"
      ]
    },
    "M3": {
      "id": "M3",
      "key": "selling",
      "order": 3,
      "title": "核心卖点",
      "stepLabel": "核心卖点",
      "intro": "不用想广告词，先定方向：系统推荐、自己挑，或你最想讲的那一句。",
      "why": "卖点决定视频重点和演示动作。",
      "baseQuestionId": "m3_selling",
      "questionIds": [
        "m3_selling",
        "m3_pick",
        "m3_emphasis",
        "m3_concern"
      ]
    },
    "M4": {
      "id": "M4",
      "key": "materials",
      "order": 4,
      "title": "可拍素材",
      "stepLabel": "可拍素材",
      "intro": "能拍到什么，决定视频里拿什么做证明。",
      "why": "素材决定画面和证明方式；没有素材会给替代拍法。",
      "baseQuestionId": "m4_materials",
      "questionIds": [
        "m4_materials",
        "m4_demo"
      ]
    },
    "M5": {
      "id": "M5",
      "key": "offer",
      "order": 5,
      "title": "进房权益",
      "stepLabel": "进房权益",
      "intro": "这是观众“为什么要现在进直播间”的理由。",
      "why": "决定结尾的进房理由；没确定就绝不编数字。",
      "baseQuestionId": "m5_offer",
      "questionIds": [
        "m5_offer",
        "m5_confirm",
        "m5_details"
      ]
    },
    "M6": {
      "id": "M6",
      "key": "live",
      "order": 6,
      "title": "直播衔接",
      "stepLabel": "直播衔接",
      "intro": "决定结尾怎么把观众带进直播间。",
      "why": "决定结尾引导话术；选“预告”会再问一句开播时间。",
      "baseQuestionId": "m6_live_status",
      "questionIds": [
        "m6_live_status",
        "m6_start_time"
      ]
    },
    "M7": {
      "id": "M7",
      "key": "shooting",
      "order": 7,
      "title": "拍摄条件",
      "stepLabel": "拍摄条件",
      "intro": "提前说你拍不了什么，脚本就不会安排做不到的动作。",
      "why": "避免脚本给出拍不了的设计；不露脸会再问一句呈现方式。",
      "baseQuestionId": "m7_shooting",
      "questionIds": [
        "m7_shooting",
        "m7_noface_presentation"
      ]
    },
    "M8": {
      "id": "M8",
      "key": "other",
      "order": 8,
      "title": "其他偏好",
      "stepLabel": "其他偏好",
      "intro": "最后一点：多长、什么风格，有没有必须说或不能说的。",
      "why": "决定分秒结构和表达方式。",
      "baseQuestionId": "m8_duration_style",
      "questionIds": [
        "m8_duration_style",
        "m8_custom_duration",
        "m8_custom_style",
        "m8_notes"
      ]
    }
  },
  "questions": {
    "m1_product": {
      "id": "m1_product",
      "module": "M1",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "single",
      "required": true,
      "title": "这次主要推哪款产品？",
      "help": "选一个就好。不用写广告词，选对大类就行。",
      "why": "产品类型会决定我们推荐的人群、卖点和拍摄动作。",
      "whyLabel": "为什么问这个",
      "example": "例：这次主推「轻透持妆粉底液」，30ml 正装。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "还没定（系统推荐）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题四选一，拿不准选“还没定”即可"
      },
      "options": {
        "library": {
          "value": "library",
          "label": "从产品库里选",
          "description": "已经建档的产品，资料和卖点可以直接用",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "custom": {
          "value": "custom",
          "label": "没建档的新产品",
          "description": "我帮你补两个关键信息：产品类型和价位",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "update": {
          "value": "update",
          "label": "产品资料有更新",
          "description": "新色号、新规格、新价格、新包装都算",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "还没定，先用系统推荐",
          "description": "按底妆通用款给一版脚本，之后可以改",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m1_pick_product": {
      "id": "m1_pick_product",
      "module": "M1",
      "level": "followup",
      "depth": 1,
      "parent": "m1_product",
      "type": "single",
      "required": false,
      "title": "选哪一款？",
      "help": "产品库里的资料会直接带进脚本；没有你要的，也可以先用系统推荐款。（当前为示例产品库，可在设置里维护）",
      "why": "知道具体是哪一款，色号、卖点和演示才能写准。",
      "whyLabel": "为什么问这个",
      "example": "例：选产品库里的「轻透持妆粉底液 30ml」。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "__system_recommend__",
        "label": "系统推荐款"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": {
        "source": "product_library",
        "value_field": "id",
        "label_field": "name",
        "description_fields": [
          "category_label",
          "price_band_label",
          "spec_summary"
        ],
        "position": "start",
        "empty_fallback": [
          {
            "value": "__system_recommend__",
            "label": "用系统推荐款",
            "description": "还没有产品库，先用推荐款"
          }
        ]
      },
      "skip": {
        "allowed": true,
        "label": "先用系统推荐款",
        "hint": "稍后可以在产品库补",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "__system_recommend__": {
          "value": "__system_recommend__",
          "label": "用系统推荐款",
          "description": "按底妆通用款推荐，稍后可以改",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m1_spec": {
      "id": "m1_spec",
      "module": "M1",
      "level": "followup",
      "depth": 2,
      "parent": "m1_pick_product",
      "type": "single",
      "required": false,
      "title": "这次的规格 / 色号是哪个？",
      "help": "有多个规格或色号时选一下，脚本里会写准；只有一个就选“按主推规格”。",
      "why": "规格色号写对了，观众才知道进来买的是不是自己要的。",
      "whyLabel": "为什么问这个",
      "example": "例：自然色 02、30ml 正装。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "default_spec",
        "label": "按主推规格"
      },
      "defaultNote": "",
      "contextNote": "接着你前面选的产品，补一个规格/色号就行。",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": {
        "source": "product_specs",
        "of_question": "m1_pick_product",
        "value_field": "id",
        "label_field": "label",
        "position": "start",
        "empty_fallback": [
          {
            "value": "default_spec",
            "label": "就按主推规格",
            "description": "这款只有一个规格"
          }
        ]
      },
      "skip": {
        "allowed": true,
        "label": "先跳过",
        "hint": "按主推规格写",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "default_spec": {
          "value": "default_spec",
          "label": "就按主推规格",
          "description": "不特别指定",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "不清楚 / 你来定",
          "description": "脚本按主推规格写，不写死色号",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m1_custom_category": {
      "id": "m1_custom_category",
      "module": "M1",
      "level": "followup",
      "depth": 1,
      "parent": "m1_product",
      "type": "single",
      "required": false,
      "title": "这款产品属于哪一类？",
      "help": "按最接近的选，后面的人群和卖点推荐会按这个类型来。",
      "why": "产品类型是后面所有推荐的基础，选大类就够。",
      "whyLabel": "为什么问这个",
      "example": "例：新品是一支粉底液。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "按底妆通用（系统默认）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "不确定，先按通用",
        "hint": "按底妆通用处理",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "foundation": {
          "value": "foundation",
          "label": "粉底液",
          "description": "液体底妆，遮瑕和持妆是重点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "cushion": {
          "value": "cushion",
          "label": "气垫",
          "description": "方便补妆，服帖和持妆是重点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "powder": {
          "value": "powder",
          "label": "散粉 / 蜜粉",
          "description": "定妆控油，粉感和持妆是重点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "primer": {
          "value": "primer",
          "label": "妆前 / 隔离",
          "description": "打底服帖，毛孔和保湿是重点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "concealer": {
          "value": "concealer",
          "label": "遮瑕",
          "description": "遮瑕力与不卡纹是重点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "other": {
          "value": "other",
          "label": "其他底妆/彩妆",
          "description": "按底妆通用逻辑给建议",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "不确定（按底妆通用）",
          "description": "先用通用款推荐，之后能改",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m1_custom_price": {
      "id": "m1_custom_price",
      "module": "M1",
      "level": "followup",
      "depth": 2,
      "parent": "m1_custom_category",
      "type": "single",
      "required": false,
      "title": "大概在什么价位？",
      "help": "用来定结尾的价格锚点说法，不需要精确到个位数。",
      "why": "价位决定结尾怎么说“值不值”，也影响权益推荐。",
      "whyLabel": "为什么问这个",
      "example": "例：日常卖 99 元，活动价在直播间说。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unknown",
        "label": "不方便说（系统默认不写价格）"
      },
      "defaultNote": "",
      "contextNote": "接着你前面填的产品类型，补一个价位就行。",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过",
        "hint": "脚本不写具体价格",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "under_60": {
          "value": "under_60",
          "label": "60 元内",
          "description": "入门价，主打划算",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "60_120": {
          "value": "60_120",
          "label": "60–120 元",
          "description": "日常平价价位",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "120_300": {
          "value": "120_300",
          "label": "120–300 元",
          "description": "中端价位，讲价值和妆效",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "over_300": {
          "value": "over_300",
          "label": "300 元以上",
          "description": "偏高端，讲成分和体验",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unknown": {
          "value": "unknown",
          "label": "不方便说 / 还没定",
          "description": "脚本不写具体价格",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m1_update_note": {
      "id": "m1_update_note",
      "module": "M1",
      "level": "followup",
      "depth": 1,
      "parent": "m1_product",
      "type": "multi",
      "required": false,
      "title": "这次更新了什么？",
      "help": "多选。脚本会把“新变化”放在钩子或卖点里，观众更容易停下来看。",
      "why": "更新点就是这次视频的“新鲜理由”，值得优先讲。",
      "whyLabel": "为什么问这个",
      "example": "例：这次新增 3 个色号、换了新包装。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 5 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [],
        "label": "这次不单独讲更新点"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 5,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过",
        "hint": "不单独讲更新点",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "new_shade": {
          "value": "new_shade",
          "label": "新色号 / 新肤色",
          "description": "增加了适合的颜色",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "new_spec": {
          "value": "new_spec",
          "label": "新规格 / 新容量",
          "description": "加量、换装、出小样装",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "new_price": {
          "value": "new_price",
          "label": "新价格",
          "description": "降价、上新活动价",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "new_package": {
          "value": "new_package",
          "label": "新包装",
          "description": "换包装、限定款",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "new_formula": {
          "value": "new_formula",
          "label": "新成分 / 新配方",
          "description": "升级了配方",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "other": {
          "value": "other",
          "label": "其他（可补充）",
          "description": "上面没有就写一句",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m2_audience": {
      "id": "m2_audience",
      "module": "M2",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "single",
      "required": true,
      "title": "这条视频主要拍给谁看？",
      "help": "想清楚“目标顾客是谁”，第一句话才写得准。拿不准就选最后一个。",
      "why": "人群决定钩子说什么、举什么例子，也决定要不要多问一句目标顾客的困扰。",
      "whyLabel": "为什么问这个",
      "example": "例：主要拍给油皮、下午容易出油的上班族。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "还没想好（系统推荐人群）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题四选一，拿不准选“还没想好”即可"
      },
      "options": {
        "existing": {
          "value": "existing",
          "label": "老顾客复购",
          "description": "用过你家产品，想让顾客再来买或换新",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "specific": {
          "value": "specific",
          "label": "明确的一类人",
          "description": "比如油皮、学生党、化妆新手，会再问一句最烦什么",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "broad": {
          "value": "broad",
          "label": "泛人群，先扩大曝光",
          "description": "讲通用利益点，不特别针对某一类人",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "还没想好，你帮我定",
          "description": "按产品类型给一个推荐人群",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m2_persona": {
      "id": "m2_persona",
      "module": "M2",
      "level": "followup",
      "depth": 1,
      "parent": "m2_audience",
      "type": "single",
      "required": false,
      "title": "主要是哪类人？",
      "help": "越具体越好。选不到就选“其他”，写一个也行。",
      "why": "知道具体是谁，钩子第一句就能直接戳中目标顾客。",
      "whyLabel": "为什么问这个",
      "example": "例：油皮 / 混油，下午 T 区容易出油。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "__profile_persona__",
        "label": "按产品类型的推荐人群"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "不确定，用推荐人群",
        "hint": "按产品类型推荐人群",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "oil_skin": {
          "value": "oil_skin",
          "label": "油皮 / 混油",
          "description": "怕脱妆、下午出油",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "dry_skin": {
          "value": "dry_skin",
          "label": "干皮 / 混干",
          "description": "怕卡粉、起皮",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "office": {
          "value": "office",
          "label": "上班族",
          "description": "通勤要持妆、没时间补妆",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "students": {
          "value": "students",
          "label": "学生党",
          "description": "预算有限、想一支搞定",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "mom": {
          "value": "mom",
          "label": "宝妈",
          "description": "时间紧、求快",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "beginner": {
          "value": "beginner",
          "label": "化妆新手",
          "description": "不会选色号、怕上手难",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "sensitive": {
          "value": "sensitive",
          "label": "敏感肌",
          "description": "怕闷痘、怕刺激",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "gift": {
          "value": "gift",
          "label": "送人 / 礼物",
          "description": "要拿得出手、怕不合适",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "other": {
          "value": "other",
          "label": "其他（写一个）",
          "description": "上面没有就自己写",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m2_problem": {
      "id": "m2_problem",
      "module": "M2",
      "level": "followup",
      "depth": 2,
      "parent": "m2_persona",
      "type": "text",
      "required": false,
      "title": "这类顾客最想解决的一个问题是什么？",
      "help": "一句话就行。可以顺带说下一般什么场景下用（上班、约会、夏天出油）。",
      "why": "痛点越具体，钩子越像在说目标顾客，观众更愿意停下来看。",
      "whyLabel": "为什么问这个",
      "example": "例：早上化好妆，下午 T 区就油到反光，想找一支能撑到下班的气垫。",
      "placeholder": "例：早上化好妆，到下午 T 区就油到反光，想找一支能撑到下班的气垫",
      "examples": [
        "下午补妆总卡粉，越补越厚",
        "油皮一出门就脱妆，想要越夜越自然",
        "不会选色号，怕买白或买黄"
      ],
      "maxLength": 120,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "",
        "label": "系统默认（按产品类型的常见困扰）",
        "from": "category_profiles.problem_default"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": [
        "下午脱妆",
        "卡粉起皮",
        "出油泛光",
        "色号假白",
        "妆感厚重",
        "敏感闷痘",
        "不会选色号"
      ],
      "quickChipsByCategory": {
        "foundation": [
          "下午出油脱妆",
          "鼻翼卡粉",
          "遮瑕不够",
          "妆感厚重"
        ],
        "cushion": [
          "下午补妆卡粉",
          "越补越厚",
          "色号不自然",
          "持妆不够"
        ],
        "powder": [
          "两小时泛油光",
          "补粉结块",
          "粉感重",
          "不持久"
        ],
        "primer": [
          "底妆搓泥",
          "卡毛孔",
          "妆感不服帖",
          "闷痘"
        ],
        "concealer": [
          "黑眼圈遮不住",
          "眼下卡纹",
          "遮瑕发灰",
          "太干"
        ]
      },
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "想不出，用系统默认",
        "hint": "用产品类型的常见困扰",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {}
    },
    "m3_selling": {
      "id": "m3_selling",
      "module": "M3",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "single",
      "required": true,
      "title": "核心卖点讲什么？",
      "help": "不用想广告词，先定方向：系统推荐、自己挑，或者你心里已经有最想讲的那一句。",
      "why": "卖点决定视频重点和演示动作；选“自己讲”会多问一句。",
      "whyLabel": "为什么问这个",
      "example": "例：想重点讲「持妆 + 遮瑕」。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "没想好（系统推荐卖点）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题四选一，拿不准选“没想好”即可"
      },
      "options": {
        "recommend": {
          "value": "recommend",
          "label": "用系统推荐",
          "description": "按产品类型和人群，帮你排好 2–3 个卖点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "pick": {
          "value": "pick",
          "label": "从产品资料里挑",
          "description": "给你一份卖点清单，勾选你认可的",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "emphasis": {
          "value": "emphasis",
          "label": "我有最想讲的一点",
          "description": "你写一句，脚本围它展开",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "没想好，先系统推荐",
          "description": "生成后可以再改",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m3_pick": {
      "id": "m3_pick",
      "module": "M3",
      "level": "followup",
      "depth": 1,
      "parent": "m3_selling",
      "type": "multi",
      "required": false,
      "title": "勾选你想讲的卖点（最多 3 个）",
      "help": "选你产品真的做得到、又能拍出来的。描述用“实测/实拍为准”的说法，不写绝对化承诺。",
      "why": "自己挑的卖点最准，脚本会围绕这几条安排证明。",
      "whyLabel": "为什么问这个",
      "example": "例：勾选「持妆久」「遮瑕力」两项就够了。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 3 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [
          "__system_recommend__"
        ],
        "label": "系统推荐卖点",
        "from": "category_profiles.sell_recommend"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 3,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "让系统推荐",
        "hint": "按产品类型推荐卖点",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "long_wear": {
          "value": "long_wear",
          "label": "持妆久",
          "description": "配合实测时长说明更可信（如 8 小时对比）",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "oil_control": {
          "value": "oil_control",
          "label": "控油不泛油",
          "description": "出油后不容易斑驳",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "coverage": {
          "value": "coverage",
          "label": "遮瑕力",
          "description": "以实拍对比为准（不承诺“全遮住”）",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "thin_light": {
          "value": "thin_light",
          "label": "轻薄不闷",
          "description": "妆感轻、不糊脸",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "fit": {
          "value": "fit",
          "label": "服帖不卡粉",
          "description": "推开顺、不卡纹",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "color": {
          "value": "color",
          "label": "色号自然",
          "description": "以试色 / 实拍为准（不承诺“完全不假白”）",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "no_cake": {
          "value": "no_cake",
          "label": "补妆不卡粉",
          "description": "以实拍为准（补妆后不卡粉）",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "skincare": {
          "value": "skincare",
          "label": "养肤 / 成分温和",
          "description": "肤感温和（敏感肌建议先局部试用；不作功效承诺）",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "pore": {
          "value": "pore",
          "label": "隐形毛孔",
          "description": "妆前打底更平滑",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "matte": {
          "value": "matte",
          "label": "妆感雾面",
          "description": "不油光的哑光感",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "value": {
          "value": "value",
          "label": "性价比高",
          "description": "价格和用量都划算",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "package": {
          "value": "package",
          "label": "包装好看 / 送人体面",
          "description": "拿得出手",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "__system_recommend__": {
          "value": "__system_recommend__",
          "label": "让系统推荐",
          "description": "按产品类型自动选",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m3_emphasis": {
      "id": "m3_emphasis",
      "module": "M3",
      "level": "followup",
      "depth": 1,
      "parent": "m3_selling",
      "type": "text",
      "required": false,
      "title": "你最想讲的那一点是什么？",
      "help": "一句话，口语一点。脚本会围绕它安排重点和演示。",
      "why": "你最有把握的那一点，往往也是最容易拍出说服力的。",
      "whyLabel": "为什么问这个",
      "example": "例：补妆补三次也不卡粉，越补越服帖。",
      "placeholder": "例：补妆补三次也不卡粉，越补越服帖",
      "examples": [
        "带妆 8 小时，鼻翼不卡粉",
        "油皮上脸也不反光，越夜越自然",
        "敏感肌上脸不闷痘"
      ],
      "maxLength": 80,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "",
        "label": "系统默认（按产品类型推荐卖点）",
        "from": "category_profiles.sell_recommend"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": [
        "带妆 8 小时不卡粉",
        "补妆三次也不厚",
        "油皮上脸不反光",
        "敏感肌上脸不闷痘",
        "遮瑕不厚重"
      ],
      "quickChipsByCategory": {
        "foundation": [
          "带妆 8 小时不卡粉",
          "遮瑕不厚重",
          "出油后不斑驳"
        ],
        "cushion": [
          "补妆不卡粉",
          "越补越服帖",
          "通勤 8 小时不脱"
        ],
        "powder": [
          "控油到晚上",
          "粉质细腻不飞粉",
          "补粉不结块"
        ],
        "primer": [
          "底妆不搓泥",
          "毛孔隐形",
          "敏感肌可用"
        ],
        "concealer": [
          "黑眼圈遮住不卡纹",
          "痘印一遮就干净",
          "不干不厚"
        ]
      },
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "我说不好，用系统推荐",
        "hint": "按产品类型推荐卖点",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {}
    },
    "m3_concern": {
      "id": "m3_concern",
      "module": "M3",
      "level": "followup",
      "depth": 2,
      "parent": "m3_emphasis",
      "type": "multi",
      "required": false,
      "title": "顾客下单前最担心什么？",
      "help": "多选。脚本会提前把这个担心“拆掉”，观众才敢下单。",
      "why": "提前回答顾虑，能减少犹豫、拉高进房和成交意愿。",
      "whyLabel": "为什么问这个",
      "example": "例：顾客最担心色号买错、下午脱妆。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 5 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [
          "none"
        ],
        "label": "没什么顾虑"
      },
      "defaultNote": "",
      "contextNote": "接着你前面写的卖点，补一句顾客的顾虑就行。",
      "maxSelect": 5,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过",
        "hint": "脚本不特别处理顾虑",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "cake": {
          "value": "cake",
          "label": "怕卡粉 / 浮粉",
          "description": "上脸不服帖",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "fade": {
          "value": "fade",
          "label": "怕脱妆 / 不持久",
          "description": "到下午就花",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "breakout": {
          "value": "breakout",
          "label": "怕闷痘 / 闷闭口",
          "description": "怕成分刺激",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "shade": {
          "value": "shade",
          "label": "怕色号买错",
          "description": "怕太白发灰",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unnatural": {
          "value": "unnatural",
          "label": "怕妆感假",
          "description": "怕厚重、不自然",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "price": {
          "value": "price",
          "label": "怕不划算",
          "description": "怕买贵、赠品少",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "none": {
          "value": "none",
          "label": "没什么顾虑",
          "description": "不用特别处理",
          "recommended": false,
          "exclusive": true,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m4_materials": {
      "id": "m4_materials",
      "module": "M4",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "multi",
      "required": true,
      "title": "这次能拍到哪些素材？（可多选）",
      "help": "能拍到什么决定视频里拿什么做证明。没有素材就选“暂无”，会给替代拍法。",
      "why": "素材决定画面和证明方式，也决定要不要多问一句“具体能拍哪个动作”。",
      "whyLabel": "为什么问这个",
      "example": "例：能拍产品实拍、上脸过程、左右半脸对比。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 4 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [
          "none"
        ],
        "label": "暂无素材（系统给替代拍法）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 4,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题至少选一项，没有素材选“暂无”即可"
      },
      "options": {
        "product_shot": {
          "value": "product_shot",
          "label": "产品实拍",
          "description": "整支 + 包装 + 质地，最容易拍",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "face_demo": {
          "value": "face_demo",
          "label": "上脸 / 上妆过程",
          "description": "往脸上推开的画面，最有说服力",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "before_after": {
          "value": "before_after",
          "label": "前后 / 左右对比",
          "description": "同一角度拍对比，观众一眼看懂",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "wear_test": {
          "value": "wear_test",
          "label": "持妆测试",
          "description": "几小时后再拍同一位置",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "swatch": {
          "value": "swatch",
          "label": "试色 / 手臂试色",
          "description": "展示颜色和质地",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "empty_bottle": {
          "value": "empty_bottle",
          "label": "空瓶 / 自用痕迹",
          "description": "证明自己真的在用",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "none": {
          "value": "none",
          "label": "暂无素材，只能纯口播或图文",
          "description": "系统会给替代拍法",
          "recommended": false,
          "exclusive": true,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m4_demo": {
      "id": "m4_demo",
      "module": "M4",
      "level": "followup",
      "depth": 1,
      "parent": "m4_materials",
      "type": "multi",
      "required": false,
      "title": "这些素材里，实际能拍到哪几个动作？（可多选）",
      "help": "只选真能拍到的。前后对比最好同角度、同光线，观众更容易相信。",
      "why": "具体动作决定镜头怎么排；拍不了的我们就不写。",
      "whyLabel": "为什么问这个",
      "example": "例：能拍「上脸推开」「左右半脸对比」「4 小时回拍」。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 4 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [],
        "label": "系统默认（按素材推荐拍法）",
        "from": "category_profiles.demo_recommend"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 4,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过，用推荐拍法",
        "hint": "按素材推荐拍法",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "squeeze": {
          "value": "squeeze",
          "label": "挤出 / 挖一勺，看质地",
          "description": "展示水润或粉质",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "texture": {
          "value": "texture",
          "label": "手指推开看延展",
          "description": "看顺不顺、卡不卡",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "apply_face": {
          "value": "apply_face",
          "label": "上脸推开的过程",
          "description": "边推边说，最直观",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "half_face": {
          "value": "half_face",
          "label": "左右半脸对比",
          "description": "一边上一半，差别直接看",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "same_angle": {
          "value": "same_angle",
          "label": "同角度同光线前后对比",
          "description": "观众最信这种",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "hours_later": {
          "value": "hours_later",
          "label": "几小时后回拍同一位置",
          "description": "展示持妆变化",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "arm_swatch": {
          "value": "arm_swatch",
          "label": "手臂试色",
          "description": "看颜色和流动感",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "empty": {
          "value": "empty",
          "label": "空瓶 / 用到底",
          "description": "证明自用",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "more": {
          "value": "more",
          "label": "还能加一个动作（可写）",
          "description": "写下你能拍的",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m5_offer": {
      "id": "m5_offer",
      "module": "M5",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "multi",
      "required": true,
      "title": "进直播间能拿到什么？（可多选）",
      "help": "这是结尾“为什么要现在进直播间”的理由。还没定就选“暂未确定”，脚本先不写数字。",
      "why": "决定结尾的进房理由，也决定要不要写具体价格、赠品和时间。",
      "whyLabel": "为什么问这个",
      "example": "例：有直播价、赠品小样、拍一发多。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 4 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [
          "none"
        ],
        "label": "暂未确定（不写数字）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 4,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题至少选一项，没定选“暂未确定”即可"
      },
      "options": {
        "price": {
          "value": "price",
          "label": "直播价 / 直降",
          "description": "比平时便宜",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "gift": {
          "value": "gift",
          "label": "赠品 / 小样",
          "description": "买就送",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "bundle": {
          "value": "bundle",
          "label": "套装 / 拍一发多",
          "description": "一次拿到更多",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "coupon": {
          "value": "coupon",
          "label": "专属券 / 报暗号",
          "description": "从视频进来才有",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "lottery": {
          "value": "lottery",
          "label": "抽奖 / 秒杀",
          "description": "限时限量（需符合平台活动规则）",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "none": {
          "value": "none",
          "label": "暂未确定（先不写数字）",
          "description": "脚本用通用进房理由，不编数字",
          "recommended": false,
          "exclusive": true,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m5_confirm": {
      "id": "m5_confirm",
      "module": "M5",
      "level": "followup",
      "depth": 1,
      "parent": "m5_offer",
      "type": "single",
      "required": false,
      "title": "这些活动信息现在能确定吗？",
      "help": "能定就写死数字；还在谈就先按大概写，脚本会标“待确认”；完全没定就不写数字。",
      "why": "确认状态决定脚本能不能写具体价格和赠品，避免说错。",
      "whyLabel": "为什么问这个",
      "example": "例：价格和赠品都已经确定，可以直接写。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unknown",
        "label": "还没定（不写数字）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过（按没定处理）",
        "hint": "按未确定处理，不写数字",
        "onSkip": "default",
        "summaryMark": "待确认",
        "reason": ""
      },
      "options": {
        "confirmed": {
          "value": "confirmed",
          "label": "能确定，数字都有",
          "description": "价格、赠品、时间都能定下来",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "draft": {
          "value": "draft",
          "label": "还在谈，先按大概写",
          "description": "脚本会标“待确认”",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unknown": {
          "value": "unknown",
          "label": "还没定，先不写数字",
          "description": "用通用进房理由",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m5_details": {
      "id": "m5_details",
      "module": "M5",
      "level": "followup",
      "depth": 2,
      "parent": "m5_confirm",
      "type": "text",
      "required": false,
      "title": "把活动细节写一下",
      "help": "价格、赠品、时间、限制，知道多少写多少；开播时间以 M6 为准，写不全也没关系，总结页会标出还没填的类别。写不写具体数字，脚本会按上面的确认状态处理。",
      "why": "数字写清楚，结尾进房理由才具体，观众才愿意现在进。",
      "whyLabel": "为什么问这个",
      "example": "例：今晚 20:00 开播，直播价 159（平时 199），拍一发六，前 100 名送小样。",
      "placeholder": "例：今晚 20:00–23:00，粉底液直播价 159（平时 199），拍一发六，前 100 名送小样，每人限购 2 件",
      "examples": [
        "直播价 129，买正装送 2 个小样，今晚 8 点开播",
        "拍一发四，报暗号「视频」再减 10 元"
      ],
      "maxLength": 160,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "",
        "label": "未填写活动细节（不写数字）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": [
        "直播价 XX 元",
        "拍一发六",
        "前 100 名送小样",
        "每人限购 2 件",
        "价保以平台规则为准",
        "赠品以直播间为准"
      ],
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "先跳过（不写数字）",
        "hint": "脚本不写具体活动数字",
        "onSkip": "default",
        "summaryMark": "未确认",
        "reason": ""
      },
      "options": {}
    },
    "m6_live_status": {
      "id": "m6_live_status",
      "module": "M6",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "single",
      "required": true,
      "title": "视频和直播怎么衔接？",
      "help": "决定结尾怎么引导观众进直播间。没定就选最后一个。",
      "why": "决定结尾引导话术；选“预告”会再问一句开播时间。",
      "whyLabel": "为什么问这个",
      "example": "例：今晚 8 点直播，这条视频用来预告。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unknown",
        "label": "还没定（通用进房话术）"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题三选一，拿不准选“还没定”即可"
      },
      "options": {
        "live": {
          "value": "live",
          "label": "正在直播 / 马上开播",
          "description": "结尾直接喊“点进来”",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "preview": {
          "value": "preview",
          "label": "直播预告",
          "description": "约好时间，到点进房",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unknown": {
          "value": "unknown",
          "label": "还没定",
          "description": "用通用进房话术",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m6_start_time": {
      "id": "m6_start_time",
      "module": "M6",
      "level": "followup",
      "depth": 1,
      "parent": "m6_live_status",
      "type": "single",
      "required": false,
      "title": "预计什么时候开播？",
      "help": "写具体时间更清楚，比如“今晚 8 点”。",
      "why": "有时间点，结尾引导才具体，观众才知道几点来。",
      "whyLabel": "为什么问这个",
      "example": "例：今晚 8 点。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "还不确定（不写具体时间）"
      },
      "defaultNote": "跳过时脚本 CTA 用“以直播间公告为准”，不编造具体时间。",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "还不确定，用通用说法",
        "hint": "不写具体时间，结尾用“以直播间公告为准”",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "tonight_8": {
          "value": "tonight_8",
          "label": "今晚 8 点",
          "description": "最常见的晚场",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "tonight_9": {
          "value": "tonight_9",
          "label": "今晚 9 点",
          "description": "晚场",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "tomorrow_8": {
          "value": "tomorrow_8",
          "label": "明天 8 点",
          "description": "次日场",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "daily_8": {
          "value": "daily_8",
          "label": "每天晚 8 点",
          "description": "固定场次",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "weekend": {
          "value": "weekend",
          "label": "周末场",
          "description": "周末开播",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "还不确定（用通用说法）",
          "description": "脚本不写具体时间",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m7_shooting": {
      "id": "m7_shooting",
      "module": "M7",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "multi",
      "required": true,
      "title": "拍摄条件怎么样？（可多选）",
      "help": "提前说你拍不了什么，脚本就不会安排做不到的动作。",
      "why": "避免脚本给出拍不了的设计；不露脸会多问一句呈现方式。",
      "whyLabel": "为什么问这个",
      "example": "例：能真人出镜、在家桌面拍、只有手机。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "可多选，最多 4 个",
      "followUpHint": "补充一问",
      "default": {
        "value": [
          "no_limit"
        ],
        "label": "没什么限制"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": 4,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题至少选一项，没限制选“没什么限制”即可"
      },
      "options": {
        "face_yes": {
          "value": "face_yes",
          "label": "我能真人出镜",
          "description": "可以让真人上镜讲",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": "face",
          "allowOther": false
        },
        "face_no": {
          "value": "face_no",
          "label": "不方便露脸",
          "description": "可以拍手、产品、场景",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": "face",
          "allowOther": false
        },
        "venue_home": {
          "value": "venue_home",
          "label": "在家 / 桌面拍",
          "description": "化妆台、书桌",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "venue_fixed": {
          "value": "venue_fixed",
          "label": "有固定场地 / 背景",
          "description": "棚拍或固定角落",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "phone": {
          "value": "phone",
          "label": "只有手机拍",
          "description": "没有相机",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "time_short": {
          "value": "time_short",
          "label": "拍摄时间很紧（半小时内）",
          "description": "需要一次拍完",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "reuse_last": {
          "value": "reuse_last",
          "label": "想沿用上次的布置 / 机位",
          "description": "保持账号统一感",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "no_limit": {
          "value": "no_limit",
          "label": "没什么限制",
          "description": "先按常规安排",
          "recommended": false,
          "exclusive": true,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m7_noface_presentation": {
      "id": "m7_noface_presentation",
      "module": "M7",
      "level": "followup",
      "depth": 1,
      "parent": "m7_shooting",
      "type": "single",
      "required": false,
      "title": "不露脸的话，用哪种方式拍？",
      "help": "不露脸也能拍出说服力：手部动作 + 对比 + 大字字幕。",
      "why": "不露脸也能有画面重点，脚本会按你选的方式排镜头。",
      "whyLabel": "为什么问这个",
      "example": "例：用手部特写 + 大字字幕。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "auto",
        "label": "听系统推荐"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "听系统推荐",
        "hint": "按素材自动排呈现方式",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "hands": {
          "value": "hands",
          "label": "手部操作特写",
          "description": "挤、推、按，手替脸出镜",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "product_only": {
          "value": "product_only",
          "label": "只拍产品 + 包装 + 质地",
          "description": "干净、好拍",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "scene": {
          "value": "scene",
          "label": "生活场景 + 字幕",
          "description": "化妆台、包里、通勤场景",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "textcard": {
          "value": "textcard",
          "label": "纯产品图 + 大字字幕",
          "description": "最快出片",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "auto": {
          "value": "auto",
          "label": "听系统推荐",
          "description": "按你选的素材自动排",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m8_duration_style": {
      "id": "m8_duration_style",
      "module": "M8",
      "level": "base",
      "depth": 0,
      "parent": null,
      "type": "single",
      "required": true,
      "title": "想要多长、什么风格？",
      "help": "拿不准就选“听系统推荐”，会按产品类型和卖点自动给一个。",
      "why": "时长和风格决定分秒结构与表达方式。",
      "whyLabel": "为什么问这个",
      "example": "例：60 秒 · 真实测评风。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "auto",
        "label": "听系统推荐"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": false,
        "label": "先跳过",
        "hint": "不清楚 / 暂不确定？可以直接跳过，我们用系统推荐补上，之后能改。",
        "onSkip": "default",
        "summaryMark": "系统默认",
        "reason": "基础题四选一，拿不准选“听系统推荐”即可"
      },
      "options": {
        "auto": {
          "value": "auto",
          "label": "听系统推荐",
          "description": "按产品与卖点自动选时长和风格",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s30_review": {
          "value": "s30_review",
          "label": "30 秒 · 真实测评风",
          "description": "快速讲一个点 + 一段证明",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s60_review": {
          "value": "s60_review",
          "label": "60 秒 · 完整演示风",
          "description": "有时间做前后对比、持妆测试",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s30_friend": {
          "value": "s30_friend",
          "label": "30 秒 · 闺蜜种草风",
          "description": "像跟朋友聊天，轻快",
          "recommended": true,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s60_lecture": {
          "value": "s60_lecture",
          "label": "60 秒 · 干货讲解风",
          "description": "讲清一个成分或用法",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "custom": {
          "value": "custom",
          "label": "自己定（时长 + 风格）",
          "description": "会再问两个小问题",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "notes": {
          "value": "notes",
          "label": "我有必须说 / 不能说的内容",
          "description": "写进脚本注意事项",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m8_custom_duration": {
      "id": "m8_custom_duration",
      "module": "M8",
      "level": "followup",
      "depth": 1,
      "parent": "m8_duration_style",
      "type": "single",
      "required": false,
      "title": "想要多长？",
      "help": "15 秒只够讲一个点；90 秒要有足够素材撑住。",
      "why": "时长直接决定分秒结构和镜头数量。",
      "whyLabel": "为什么问这个",
      "example": "例：60 秒。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "听推荐（按产品自动选）",
        "from": "category_profiles.duration_seconds"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "听系统推荐",
        "hint": "按产品类型推荐时长",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "s15": {
          "value": "s15",
          "label": "15 秒",
          "description": "只讲一个点，最快",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s30": {
          "value": "s30",
          "label": "30 秒",
          "description": "标准长度，够讲一个卖点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s45": {
          "value": "s45",
          "label": "45 秒",
          "description": "能多讲一点证明",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s60": {
          "value": "s60",
          "label": "60 秒",
          "description": "完整演示",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "s90": {
          "value": "s90",
          "label": "90 秒",
          "description": "内容要够多",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "听推荐",
          "description": "按产品和素材自动选",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m8_custom_style": {
      "id": "m8_custom_style",
      "module": "M8",
      "level": "followup",
      "depth": 2,
      "parent": "m8_custom_duration",
      "type": "single",
      "required": false,
      "title": "更想要哪种风格？",
      "help": "按你的拍摄条件选，选不出来就听推荐。",
      "why": "风格决定口播语气和画面节奏。",
      "whyLabel": "为什么问这个",
      "example": "例：真实测评。",
      "placeholder": "",
      "examples": [],
      "maxLength": null,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "unsure",
        "label": "听推荐（按产品自动选）",
        "from": "category_profiles.style"
      },
      "defaultNote": "",
      "contextNote": "接着你刚才选的时长，定一下风格就好。",
      "maxSelect": null,
      "quickChips": null,
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "听系统推荐",
        "hint": "按产品类型推荐风格",
        "onSkip": "profile_default",
        "summaryMark": "系统默认",
        "reason": ""
      },
      "options": {
        "review": {
          "value": "review",
          "label": "真实测评",
          "description": "边用边说，重体验",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "lecture": {
          "value": "lecture",
          "label": "干货讲解",
          "description": "讲成分、讲用法",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "friend": {
          "value": "friend",
          "label": "闺蜜种草",
          "description": "轻松聊天感",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "compare": {
          "value": "compare",
          "label": "对比测评",
          "description": "左右/前后对比",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "story": {
          "value": "story",
          "label": "场景剧情",
          "description": "小剧场带出卖点",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        },
        "unsure": {
          "value": "unsure",
          "label": "听推荐",
          "description": "按产品自动选",
          "recommended": false,
          "exclusive": false,
          "exclusiveGroup": null,
          "allowOther": false
        }
      }
    },
    "m8_notes": {
      "id": "m8_notes",
      "module": "M8",
      "level": "followup",
      "depth": 1,
      "parent": "m8_duration_style",
      "type": "text",
      "required": false,
      "title": "有必须说、或绝对不能说的吗？",
      "help": "比如“必须说成分（按包装标注）”“不能说最白/绝对/保证不脱妆”。会写进脚本注意事项；与拍摄条件冲突时以 M7 为准。",
      "why": "把你的禁区变成硬约束，脚本和合规检查都会照着做。",
      "whyLabel": "为什么问这个",
      "example": "例：必须说「适合日常通勤」；不能说「最白」「永久」「保证不脱妆」。",
      "placeholder": "例：必须说成分（以包装标注为准）；不能说“最白”“永久”“保证不脱妆”",
      "examples": [
        "必须说成分（以包装标注为准）",
        "不能说价格，价格只在直播间报",
        "不能说“最白/永久”"
      ],
      "maxLength": 200,
      "multiHint": "",
      "followUpHint": "补充一问",
      "default": {
        "value": "",
        "label": "没有特别要求"
      },
      "defaultNote": "",
      "contextNote": "",
      "maxSelect": null,
      "quickChips": [
        "必须说成分/使用感",
        "不能说价格",
        "不能说“最白/永久/保证”",
        "只拍脸和手（以 M7 为准）"
      ],
      "quickChipsByCategory": null,
      "optionsDynamic": null,
      "skip": {
        "allowed": true,
        "label": "没有，跳过",
        "hint": "脚本不加额外限制",
        "onSkip": "default",
        "summaryMark": "无",
        "reason": ""
      },
      "options": {}
    }
  },
  "welcome": {
    "title": "不知道怎么拍？先理清这次推广信息",
    "body": "用 3 分钟把产品、人群、素材与权益理一遍，系统会给你一条能照着拍的脚本。不想填也可以，随时直接上传视频做诊断。",
    "bullets": [
      "可选：不填也能直接上传视频做诊断",
      "8 个小题，约 2–3 分钟（最多 14 屏、6 个追问）",
      "随时可以退出，已填内容会自动保存成草稿",
      "不确定就选“还没想好 / 暂无”，系统会给默认"
    ],
    "primaryCta": "开始理清（约 3 分钟）",
    "secondaryCta": "继续上次填写（草稿已保存）",
    "estimate": "约 2–3 分钟 · 可随时退出",
    "optionalNote": "这一步是可选的：不填也能直接上传视频做诊断。",
    "exitCta": "先不填，去上传视频",
    "entryFrom": "首页次级按钮「不知道怎么拍？先理清推广信息」/ 侧栏「量表填写」",
    "privacyNotice": "这些信息只保存在本机，用来生成你的脚本。",
    "resumeHint": "继续填写会回到上次停下的地方，答过的都保留。",
    "tips": [
      "不用写广告词，按你平时卖货的说法回答就行。",
      "不确定就选「还没想好 / 暂无」，系统会给默认，总结页还能改。",
      "填完可以生成脚本；不想填也能先上传视频做诊断。"
    ]
  },
  "progress": {
    "template": "第 {n} / {total} 题",
    "dynamicNote": "题目数量会随你的回答变化，最多 {max} 题",
    "maxScreens": 14,
    "estimate": "预计 2–3 分钟"
  },
  "summary": {
    "title": "确认一下，没问题就生成脚本",
    "subtitle": "标「系统默认」的可以直接点开改；不改也能生成。",
    "editHint": "点任意一行可以回到那题改，已填内容会保留。",
    "generateCta": "生成我的拍摄脚本",
    "saveCta": "保存到我的视频（待拍）",
    "optionalNote": "量表是可选的；没填的项会按系统默认处理，不影响生成脚本。",
    "sections": [
      {
        "module": "M1",
        "label": "主推产品",
        "question_ids": [
          "m1_product",
          "m1_pick_product",
          "m1_spec",
          "m1_custom_category",
          "m1_custom_price",
          "m1_update_note"
        ]
      },
      {
        "module": "M2",
        "label": "目标人群",
        "question_ids": [
          "m2_audience",
          "m2_persona",
          "m2_problem"
        ]
      },
      {
        "module": "M3",
        "label": "核心卖点",
        "question_ids": [
          "m3_selling",
          "m3_pick",
          "m3_emphasis",
          "m3_concern"
        ]
      },
      {
        "module": "M4",
        "label": "可拍素材",
        "question_ids": [
          "m4_materials",
          "m4_demo"
        ]
      },
      {
        "module": "M5",
        "label": "进房权益",
        "question_ids": [
          "m5_offer",
          "m5_confirm",
          "m5_details"
        ]
      },
      {
        "module": "M6",
        "label": "直播衔接",
        "question_ids": [
          "m6_live_status",
          "m6_start_time"
        ]
      },
      {
        "module": "M7",
        "label": "拍摄条件",
        "question_ids": [
          "m7_shooting",
          "m7_noface_presentation"
        ]
      },
      {
        "module": "M8",
        "label": "其他偏好",
        "question_ids": [
          "m8_duration_style",
          "m8_custom_duration",
          "m8_custom_style",
          "m8_notes"
        ]
      }
    ],
    "metaLabels": {
      "answered": "已填",
      "default": "系统默认",
      "skipped": "跳过",
      "unconfirmed": "待确认",
      "live": "直播中",
      "preview": "直播预告",
      "unknown": "未定"
    },
    "privacyNotice": "这些信息只保存在本机，用来生成你的脚本。",
    "emptyHint": "还有几项没填？没填的会按系统推荐补上，总结页可以再改。"
  },
  "errors": {
    "required": "这题选一个就好，拿不准就选“还没想好 / 还不确定”",
    "requiredMulti": "至少选一项；没有就选“暂无 / 没什么限制 / 暂未确定”",
    "maxSelect": "最多选 {n} 个，选多了脚本会抓不住重点。",
    "maxLength": "最多写 {n} 字，一句就够。",
    "network": "没能保存这一题。可能是网络断了——你的答案还在本地草稿里，点「重试」就行。",
    "saveDraft": "草稿保存失败（可能是浏览器存储满了）。先别关页面，点「重试」或清理浏览器空间后再试。",
    "generate": "脚本生成没有完成。可能是网络或服务暂时不可用；可以点「重试」；不填量表也可以先上传视频做诊断。",
    "notFound": "没找到这道题（可能草稿版本旧了）。点「重新开始」可以重填。",
    "sessionExpired": "这次填写好像断开了。别担心，已答内容保存在本地，点「继续上次填写」就能接上。"
  },
  "labels": {
    "back": "上一步",
    "next": "下一步",
    "finish": "完成，生成脚本",
    "edit": "修改",
    "optional": "可跳过",
    "defaultBadge": "系统默认",
    "unsurePrefix": "还没想好",
    "budgetCapNote": "为了不让你填太久，这题先用系统默认；总结页可以改。",
    "summaryTitle": "确认一下，没问题就生成脚本",
    "summaryDefaultHint": "标「系统默认」的项，点一下就能改，不改也能生成。",
    "generate": "生成我的拍摄脚本",
    "retry": "重试",
    "restart": "重新开始",
    "generating": "正在生成脚本…",
    "generatingHint": "大约 10–20 秒；可以先去倒杯水。",
    "saved": "已保存",
    "saving": "正在保存…",
    "navLabel": "量表填写",
    "pageTitle": "量表填写",
    "pageKicker": "可选 · 约 3 分钟",
    "optionalTag": "可选",
    "notRequiredNote": "填写不是必需的：不填也能直接上传视频做诊断。",
    "skipAll": "先不填，直接上传视频",
    "exitHint": "随时可以退出；已填内容会保存成草稿，下次接着填。",
    "draftSaved": "草稿已保存",
    "draftResumeCta": "继续填写",
    "draftRestartCta": "重新开始",
    "completedCta": "生成脚本",
    "saveCta": "保存到我的视频（待拍）",
    "boundaryNote": "最多 14 屏、6 个追问，约 2–3 分钟；随时可退出。"
  },
  "llmClarify": {
    "tag": "补充一问（可不答）",
    "whyLabel": "为什么问这个",
    "skipLabel": "跳过，用系统推荐",
    "maxOneHint": "最多只多问这一句，不会一直追问。"
  },
  "review": {
    "reviewed_by": "product-ux-content",
    "reviewed_at": "2026-11-06",
    "overall": "schema v1.0.0 文案整体可读、亲切，结构与边界清楚。以下为合规/措辞建议，建议 product-survey 回写 schema（本文件不改 schema）。",
    "P0": [
      {
        "id": "m3_pick:sensitive_friendly",
        "field": "options[].description",
        "current": "养肤 / 成分温和 →「敏感肌也能用」",
        "suggestion": "改为「肤感温和（敏感肌建议先局部试用，不作绝对承诺）」",
        "reason": "「敏感肌也能用」属于需检测/依据的功效性宣称，脚本与视频会引用，存在合规风险。"
      },
      {
        "id": "copy:required_error",
        "field": "copy.required_error",
        "current": "这题选一个就好，或者选“还没想好 / 暂无”",
        "suggestion": "按题型分两句：基础单选「这题需要选一下；拿不准选“还没想好”，我们用系统推荐补上」；多选「至少选一项；没有就选“暂无/没什么限制”」",
        "reason": "部分题没有“还没想好/暂无”选项（如 M3 卖点、M8 时长），统一话术会误导；且必答题应按单选/多选分别提示。"
      },
      {
        "id": "m6_start_time:default",
        "field": "default.label / copy",
        "current": "default.value=unsure，label=「今晚 8 点（系统默认）」",
        "suggestion": "明确语义：选「还不确定」时脚本用「通用说法（不写具体时间）」；若确实要默认今晚 8 点，应把 value 改成具体时间选项并标注“系统默认”。",
        "reason": "value 与 label 语义不一致，总结页/脚本可能显示“今晚 8 点”但实际按“不确定”处理，用户会困惑。"
      }
    ],
    "P1": [
      {
        "id": "m3_pick:long_wear",
        "field": "options[].description",
        "current": "持妆久 →「从早到晚不容易脱」",
        "suggestion": "「持妆更久（配合实测时长说明，如 8 小时）」",
        "reason": "“从早到晚”暗示具体时长，建议与实测/参数对齐，避免无法验证。"
      },
      {
        "id": "m3_pick:shade_fit",
        "field": "options[].description",
        "current": "色号自然 →「不假白、不暗沉」",
        "suggestion": "「更接近自己肤色（以试色为准）」",
        "reason": "“不假白、不暗沉”是效果承诺，建议改为相对表述。"
      },
      {
        "id": "m3_pick:coverage",
        "field": "options[].description",
        "current": "遮瑕力 →「痘印、泛红能盖住」",
        "suggestion": "「痘印/泛红遮盖更自然（以实拍为准）」",
        "reason": "“能盖住”偏绝对，改为可验证的相对表述更稳。"
      },
      {
        "id": "m3_pick:refill",
        "field": "options[].description",
        "current": "补妆不卡粉 →「叠涂也不厚不结块」",
        "suggestion": "「补妆更服帖（以实拍为准）」",
        "reason": "叠涂效果需实测支撑，建议加“以实拍为准”。"
      },
      {
        "id": "m2_problem:help",
        "field": "help",
        "current": "…停留率越高。",
        "suggestion": "把“停留率”改为“观众更愿意停下来看”",
        "reason": "“停留率”偏运营指标，商家不一定懂；面向商家的帮助文案宜用结果性说法。"
      }
    ],
    "P2": [
      {
        "id": "copy:progress_dynamic_note",
        "suggestion": "“最多 {max} 题”建议直接算成 14，或显示“最多 14 题”避免占位符漏替换。"
      },
      {
        "id": "m4_materials:options",
        "suggestion": "多选项较多（7 项），建议 UI 分组“有素材/暂无”，减少选择压力。"
      },
      {
        "id": "m8_duration_style:options",
        "suggestion": "7 个选项偏多，可把“30s 测评/60s 演示/闺蜜/干货”折叠为推荐 2 项 + “查看更多”。"
      }
    ]
  },
  "copyRevision": "r6-optional-2026-11-07",
  "entry": {
    "required": false,
    "optional": true,
    "first_run_gate": false,
    "can_exit_anytime": true,
    "can_skip_without_answers": true,
    "entry_points": [
      "首页次级按钮「不知道怎么拍？先理清推广信息」",
      "侧栏导航「量表填写」"
    ],
    "after_complete": [
      "生成脚本",
      "保存到我的视频（待拍）"
    ],
    "note": "量表不再强制：不填也能直接上传视频做诊断；任何时候退出，已填内容都会自动保存成草稿。"
  },
  "navigation": {
    "label": "量表填写",
    "route": "#/survey",
    "nav_group": "我的工作",
    "page_title": "量表填写",
    "page_kicker": "可选 · 约 3 分钟",
    "hide_script_entry": true,
    "note": "导航与页面标题统一用「量表填写」；不单列「生成脚本」，完成后从量表页进入脚本页。"
  },
  "draft": {
    "autosave": true,
    "autosave_key": "lf_survey_draft_v1",
    "saved_label": "草稿已保存",
    "saved_hint": "已自动保存；下次回来可以接着填。",
    "resume_title": "上次填到一半",
    "resume_body": "已保存 {answered}/{total} 题；继续填写会回到上次停下的位置，答过的都保留。",
    "resume_cta": "继续填写",
    "restart_cta": "重新开始",
    "exit_hint": "随时可以退出；已填内容会保存成草稿，下次接着填。",
    "completed_hint": "已完成：可以生成脚本，或保存到我的视频（待拍）。"
  },
  "dataHints": {
    "available": true,
    "source": "deliverables/product/data/survey_options.json",
    "problemChipsByCategory": {
      "foundation": [
        {
          "value": "pain_flakey",
          "label": "下午卡粉斑驳",
          "description": "上妆几小时后鼻翼/两颊卡粉"
        },
        {
          "value": "pain_oil_shine",
          "label": "出油脱妆",
          "description": "T 区出油、妆面斑驳"
        },
        {
          "value": "pain_cakey",
          "label": "假面厚重",
          "description": "涂上像戴面具"
        },
        {
          "value": "pain_shade_wrong",
          "label": "色号假白",
          "description": "选错色号、脸和脖子两色"
        },
        {
          "value": "pain_oxidize",
          "label": "暗沉",
          "description": "到下午变暗"
        },
        {
          "value": "pain_cover_poor",
          "label": "痘印斑点遮不住",
          "description": "需要更高遮瑕"
        },
        {
          "value": "pain_breakout",
          "label": "闷痘/敏感",
          "description": "担心长痘、敏感"
        },
        {
          "value": "pain_dry",
          "label": "干燥起皮",
          "description": "干皮起皮卡粉"
        }
      ],
      "cushion": [
        {
          "value": "pain_refill_cakey",
          "label": "补妆卡粉",
          "description": "补妆越补越斑驳"
        },
        {
          "value": "pain_short_wear",
          "label": "持妆不够",
          "description": "半天就花了"
        },
        {
          "value": "pain_low_cover",
          "label": "遮瑕不够",
          "description": "需要高一点遮瑕"
        },
        {
          "value": "pain_uneven",
          "label": "色号不均",
          "description": "补妆色差"
        },
        {
          "value": "pain_patchy",
          "label": "补妆斑驳",
          "description": "粉扑不匀"
        }
      ],
      "powder": [
        {
          "value": "pain_oil_back",
          "label": "很快出油",
          "description": "定妆没多久又油"
        },
        {
          "value": "pain_cakey_finish",
          "label": "卡粉浮粉",
          "description": "粉浮在表面"
        },
        {
          "value": "pain_heavy",
          "label": "妆感重",
          "description": "粉感强/假面"
        },
        {
          "value": "pain_flashback",
          "label": "假白反光",
          "description": "闪光灯下假白"
        }
      ],
      "primer": [
        {
          "value": "pain_pilling",
          "label": "搓泥",
          "description": "和底妆打架搓泥"
        },
        {
          "value": "pain_breakout_primer",
          "label": "闷痘",
          "description": "打底后闷"
        },
        {
          "value": "pain_short_wear_primer",
          "label": "持妆不持久",
          "description": "打底没帮助"
        },
        {
          "value": "pain_white_cast",
          "label": "假白",
          "description": "提亮过度假白"
        }
      ],
      "concealer": [
        {
          "value": "pain_not_cover",
          "label": "遮不住",
          "description": "痘印/黑眼圈遮不住"
        },
        {
          "value": "pain_creases",
          "label": "卡纹",
          "description": "眼下卡纹"
        },
        {
          "value": "pain_dry_crack",
          "label": "干裂",
          "description": "局部干裂"
        },
        {
          "value": "pain_shade_off",
          "label": "色号突兀",
          "description": "遮瑕色差明显"
        },
        {
          "value": "pain_oxidize_dark",
          "label": "暗沉",
          "description": "遮瑕处变暗"
        }
      ]
    },
    "problemChipsByScenario": {
      "commute": [
        {
          "value": "scene_commute_fast",
          "label": "早上时间紧",
          "description": "要快速上妆"
        },
        {
          "value": "scene_commute_wear",
          "label": "要扛一整天",
          "description": "通勤 8-10 小时"
        }
      ],
      "date": [
        {
          "value": "scene_date_natural",
          "label": "近距离自然",
          "description": "不要厚重假面"
        },
        {
          "value": "scene_date_photo",
          "label": "上镜好看",
          "description": "镜头下妆效"
        }
      ],
      "live": [
        {
          "value": "scene_live_offer",
          "label": "等直播福利",
          "description": "想知道直播间机制"
        },
        {
          "value": "scene_live_trust",
          "label": "主播同款可信吗",
          "description": "需要真实证明"
        }
      ],
      "outdoor": [
        {
          "value": "scene_outdoor_sweat",
          "label": "出汗出油",
          "description": "户外脱妆"
        },
        {
          "value": "scene_outdoor_sun",
          "label": "防晒叠加",
          "description": "涂防晒后搓泥"
        }
      ],
      "stay_up": [
        {
          "value": "scene_stay_dark",
          "label": "暗沉黑眼圈",
          "description": "熬夜后气色差"
        }
      ],
      "season_change": [
        {
          "value": "scene_season_dry",
          "label": "换季干燥",
          "description": "起皮卡粉"
        }
      ],
      "wedding": [
        {
          "value": "scene_wedding_long",
          "label": "全天持妆",
          "description": "仪式/酒席不脱妆"
        }
      ],
      "photo": [
        {
          "value": "scene_photo_light",
          "label": "自然光上镜",
          "description": "不假面不反光"
        }
      ],
      "travel": [
        {
          "value": "scene_travel_pack",
          "label": "便携补妆",
          "description": "随身携带"
        }
      ],
      "daily": [
        {
          "value": "scene_daily_quick",
          "label": "日常快速",
          "description": "懒人快速出门"
        }
      ]
    },
    "durationRecommendation": {
      "foundation": {
        "primary_question_value": "s60_review",
        "alternatives": [
          "s30_review"
        ],
        "reason": "粉底液讲清持妆/遮瑕需要 60s；素材少用 30s"
      },
      "cushion": {
        "primary_question_value": "s30_review",
        "alternatives": [
          "s60_review"
        ],
        "reason": "补妆场景 30s 足够"
      },
      "powder": {
        "primary_question_value": "s30_review",
        "alternatives": [
          "s60_review"
        ],
        "reason": "单品 30s"
      },
      "primer": {
        "primary_question_value": "s30_review",
        "alternatives": [
          "s60_review"
        ],
        "reason": "打底步骤 30s"
      },
      "concealer": {
        "primary_question_value": "s30_review",
        "alternatives": [
          "s60_review"
        ],
        "reason": "局部遮瑕 30s"
      }
    },
    "questionBindings": {
      "m1_product": {
        "group": "product_source",
        "usage": "基础题：产品来源"
      },
      "m1_pick_product": {
        "group": "product_library",
        "usage": "options_dynamic.source=product_library（读 product_library.json.products）"
      },
      "m1_spec": {
        "group": "product_spec",
        "usage": "规格/色号（读 product_library.products[].specs/spec_summary）"
      },
      "m1_custom_category": {
        "group": "product_category",
        "usage": "自定义产品品类（与 product_library.categories 对齐）"
      },
      "m1_custom_price": {
        "group": "custom_price_band",
        "usage": "自定义产品价位带"
      },
      "m1_update_note": {
        "group": "product_update",
        "usage": "资料更新类型"
      },
      "m2_audience": {
        "group": "audience_type",
        "usage": "人群确定方式"
      },
      "m2_persona": {
        "group": "audience_persona",
        "usage": "具体人群（可映射 audience_taxonomy）"
      },
      "m2_problem": {
        "group": "problem_chips",
        "usage": "自由文本 + 按品类/场景建议 chips（problem_chips_by_category）"
      },
      "m3_selling": {
        "group": "selling_mode",
        "usage": "卖点确定方式"
      },
      "m3_pick": {
        "group": "selling_tags",
        "usage": "卖点标签（映射 selling_point_taxonomy）"
      },
      "m3_emphasis": {
        "group": "selling_emphasis",
        "usage": "主卖点自由填写"
      },
      "m3_concern": {
        "group": "purchase_concerns",
        "usage": "购买顾虑"
      },
      "m4_materials": {
        "group": "material_types",
        "usage": "可拍素材（映射 material_suggestion_taxonomy）"
      },
      "m4_demo": {
        "group": "material_demo_actions",
        "usage": "可拍演示动作"
      },
      "m5_offer": {
        "group": "benefit_types",
        "usage": "进房权益类型"
      },
      "m5_confirm": {
        "group": "activity_confirmation",
        "usage": "活动确认状态（决定是否写数字）"
      },
      "m5_details": {
        "group": "activity_input",
        "usage": "活动详情文本（未确认不写数字）"
      },
      "m6_live_status": {
        "group": "live_status",
        "usage": "直播状态→CTA 分支"
      },
      "m6_start_time": {
        "group": "live_time_window",
        "usage": "开播时间（仅预告分支）"
      },
      "m7_shooting": {
        "group": "shooting_conditions",
        "usage": "拍摄条件（映射 shoot_face_mode/setting/equipment/limitations）"
      },
      "m7_noface_presentation": {
        "group": "noface_presentation",
        "usage": "不露脸呈现方式（映射 material_alternatives）"
      },
      "m8_duration_style": {
        "group": "duration_style",
        "usage": "时长+风格组合（映射 v30/v60 与风格）"
      },
      "m8_custom_duration": {
        "group": "duration",
        "usage": "自定义时长"
      },
      "m8_custom_style": {
        "group": "style",
        "usage": "自定义风格"
      },
      "m8_notes": {
        "group": "notes",
        "usage": "必须/禁止内容自由填写"
      }
    },
    "valueAliases": {
      "m1_product": {
        "library": "library",
        "custom": "custom",
        "update": "update",
        "unsure": "unsure"
      },
      "m1_custom_category": {
        "foundation": "foundation",
        "cushion": "cushion",
        "powder": "powder",
        "primer": "primer",
        "concealer": "concealer",
        "other": "custom",
        "unsure": "custom"
      },
      "m3_pick": {
        "long_wear": "long_wear",
        "oil_control": "oil_control",
        "coverage": "high_coverage",
        "thin_light": "lightweight",
        "fit": "natural_finish",
        "color": "shade_fit",
        "no_cake": "comfort",
        "skincare": "hydrating",
        "pore": "pore_blur",
        "matte": "matte_finish",
        "value": "value",
        "package": "convenience"
      },
      "m2_persona": {
        "oil_skin": "oily_skin",
        "dry_skin": "dry_skin",
        "office": "office_worker",
        "students": "student",
        "mom": "mom",
        "beginner": "beginner",
        "sensitive": "sensitive_skin",
        "gift": "date_goer"
      },
      "m4_materials": {
        "product_shot": "product_closeup",
        "face_demo": "face_talk",
        "before_after": "half_face",
        "wear_test": "wear_test",
        "swatch": "hand_swatch",
        "empty_bottle": "old_material",
        "none": "none"
      },
      "m4_demo": {
        "squeeze": "ingredient_show",
        "texture": "ingredient_show",
        "apply_face": "face_talk",
        "half_face": "half_face",
        "same_angle": "half_face",
        "hours_later": "wear_test",
        "arm_swatch": "hand_swatch",
        "empty": "old_material"
      },
      "m5_offer": {
        "price": "live_price",
        "gift": "gift",
        "bundle": "bundle",
        "coupon": "live_price",
        "lottery": "limited",
        "none": "none"
      },
      "m5_confirm": {
        "confirmed": "confirmed",
        "draft": "partial",
        "unknown": "undecided"
      },
      "m6_live_status": {
        "live": "live_now",
        "preview": "upcoming",
        "unknown": "undecided"
      },
      "m7_shooting": {
        "face_yes": "face_on",
        "face_no": "no_face",
        "venue_home": "home",
        "venue_fixed": "studio",
        "phone": "phone",
        "time_short": "no_time",
        "reuse_last": "old_material",
        "no_limit": "none"
      },
      "m7_noface_presentation": {
        "hands": "hand_swatch",
        "product_only": "product_closeup",
        "scene": "scene_broll",
        "textcard": "text_only",
        "auto": "hand_swatch"
      },
      "m8_duration_style": {
        "auto": "system",
        "s30_review": "30s",
        "s60_review": "60s",
        "s30_friend": "30s",
        "s60_lecture": "60s",
        "custom": "custom",
        "notes": "system"
      },
      "m8_custom_duration": {
        "s15": "15s",
        "s30": "30s",
        "s45": "45s",
        "s60": "60s",
        "s90": "90s",
        "unsure": "system"
      },
      "m8_custom_style": {
        "review": "professional",
        "lecture": "tutorial",
        "friend": "friend",
        "compare": "professional",
        "story": "story",
        "unsure": "system"
      }
    },
    "productLibrary": {
      "source": "deliverables/product/data/product_library.json",
      "sample": true,
      "note": "示例产品库：品牌为虚构示例，产品资料为演示用；商家可在设置中维护替换。所有规格/色号/价格/宣称以商家与备案信息为准。",
      "count": 13,
      "brands": [
        "LUMIÈRE",
        "AURORA",
        "VELVETINE",
        "DEWLAB",
        "SOIE",
        "PÉTALE",
        "MIRRORÉ",
        "CLOUD9"
      ],
      "categories": [
        "foundation",
        "cushion",
        "powder",
        "primer",
        "concealer"
      ]
    }
  },
  "schemaQuickChipsByCategory": null,
  "generatedAt": "2026-11-06T16:38:32.373Z"
};

  function getQuestion(id) { return DATA.questions[id] || null; }
  function getOption(qid, value) { var q = getQuestion(qid); return q && q.options[value] ? q.options[value] : null; }
  function getModule(code) { return DATA.modules[code] || null; }
  function optionList(qid) {
    var q = getQuestion(qid);
    if (!q) { return []; }
    return Object.keys(q.options).map(function (k) { return q.options[k]; });
  }

  /** 与 schema（survey_schema.json）对齐校验：题目/选项覆盖 */
  function validateAgainst(schema) {
    var s = schema || {};
    var missingQuestions = [], missingOptionLabels = [], extraQuestions = [];
    var qs = s.questions || [];
    var ids = {};
    qs.forEach(function (q) {
      ids[q.id] = 1;
      var mine = DATA.questions[q.id];
      if (!mine) { missingQuestions.push(q.id); return; }
      if (!mine.title) { missingQuestions.push(q.id + ':title'); }
      (q.options || []).forEach(function (o) {
        var v = o.value != null ? o.value : o.id;
        if (!mine.options[v] || !mine.options[v].label) { missingOptionLabels.push(q.id + '/' + v); }
      });
    });
    Object.keys(DATA.questions).forEach(function (id) { if (!ids[id]) { extraQuestions.push(id); } });
    return {
      ok: !missingQuestions.length && !missingOptionLabels.length,
      schemaVersion: s.schema_version || null,
      mismatch: { missingQuestions: missingQuestions, missingOptionLabels: missingOptionLabels, extraQuestions: extraQuestions },
      stats: { questions: qs.length, options: qs.reduce(function (n, q) { return n + (q.options || []).length; }, 0) }
    };
  }

  /** 文案自查：长度 / 术语裸奔 / 合规词（客户模式） */
  function audit() {
    var issues = [];
    Object.keys(DATA.questions).forEach(function (id) {
      var q = DATA.questions[id];
      if (!q.title) { issues.push({ level: 'P0', id: id, msg: '缺题干' }); }
      if (!q.help) { issues.push({ level: 'P1', id: id, msg: '缺帮助文案' }); }
      if (!q.why) { issues.push({ level: 'P1', id: id, msg: '缺“为什么问这个”' }); }
      if (q.title.length > 24) { issues.push({ level: 'P2', id: id, msg: '题干偏长：' + q.title.length }); }
      Object.keys(q.options).forEach(function (v) {
        var o = q.options[v];
        if (!o.label) { issues.push({ level: 'P0', id: id + '/' + v, msg: '选项缺 label' }); }
        if (o.label.length > 14) { issues.push({ level: 'P2', id: id + '/' + v, msg: '选项 label 偏长：' + o.label }); }
      });
    });
    var C = root.COMPLIANCE;
    if (C && C.checkText) {
      Object.keys(DATA.questions).forEach(function (id) {
        var q = DATA.questions[id];
        // help/why 里会出现“最好同角度”“完全没定”等建议性用词，不属于广告承诺；
        // 合规扫描只查题干 + 选项 label/描述，help/why 由人工评审（见 review）。
        var texts = [q.title].concat(Object.keys(q.options).map(function (v) { return q.options[v].label + ' ' + q.options[v].description; }));
        texts.forEach(function (t) {
          if (!t) { return; }
          var r = C.checkText(t, { mode: 'customer', activityConfirmed: true });
          // 量表 UI 文案不是广告承诺：只扫高风险类别（内部词/医疗/违规导流/夸大承诺）；
          // 「最好同角度」「绝对不能说的吗」等建议性/约束性措辞不计入广告合规命中（人工评审见 review）。
          var HARD = ['internal', 'medical', 'ban', 'exaggeration'];
          var hits = r.hits.filter(function (h) { return HARD.indexOf(h.category) >= 0; });
          var hasBlock = hits.some(function (h) { return h.severity === 'block'; });
          var hasCaution = hits.some(function (h) { return h.severity === 'caution'; });
          if (hasBlock) {
            issues.push({ level: 'P0', id: id, msg: '文案命中合规禁用：' + hits.filter(function (h) { return h.severity === 'block'; }).map(function (h) { return h.matched; }).join('/') });
          } else if (hasCaution) {
            issues.push({ level: 'P1', id: id, msg: '文案含慎用表述：' + hits.filter(function (h) { return h.severity === 'caution'; }).map(function (h) { return h.matched; }).join('/') });
          }
        });
      });
    }
    return { ok: !issues.some(function (i) { return i.level === 'P0'; }), issues: issues };
  }

  return {
    version: VERSION,
    schemaVersion: DATA.schemaVersion,
    source: DATA.source,
    generatedAt: DATA.generatedAt,
    limits: DATA.limits,
    modules: DATA.modules,
    questions: DATA.questions,
    welcome: DATA.welcome,
    progress: DATA.progress,
    summary: DATA.summary,
    errors: DATA.errors,
    labels: DATA.labels,
    llmClarify: DATA.llmClarify,
    review: DATA.review,
    dataHints: DATA.dataHints,
    schemaQuickChipsByCategory: DATA.schemaQuickChipsByCategory,
    copyRevision: DATA.copyRevision,
    entry: DATA.entry,
    navigation: DATA.navigation,
    draft: DATA.draft,
    getQuestion: getQuestion,
    getOption: getOption,
    getModule: getModule,
    optionList: optionList,
    validateAgainst: validateAgainst,
    audit: audit
  };
});