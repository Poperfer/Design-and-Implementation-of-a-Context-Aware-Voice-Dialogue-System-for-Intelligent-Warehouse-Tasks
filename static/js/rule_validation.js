// 规则验证辅助函数
// 将此文件引入admin.html或在admin.js中使用

// 验证正则表达式是否有效
function isValidRegex(pattern) {
    if (!pattern || pattern.trim() === '') return true; // 允许空值
    try {
        new RegExp(pattern);
        return true;
    } catch (e) {
        return false;
    }
}

// 获取正则表达式错误信息
function getRegexError(pattern) {
    if (!pattern || pattern.trim() === '') return null;
    try {
        new RegExp(pattern);
        return null;
    } catch (e) {
        return e.message;
    }
}

// 验证JSON格式
function isValidJSON(str) {
    if (!str || str.trim() === '') return true; // 允许空值
    try {
        JSON.parse(str);
        return true;
    } catch (e) {
        return false;
    }
}

// 获取JSON错误信息
function getJSONError(str) {
    if (!str || str.trim() === '') return null;
    try {
        JSON.parse(str);
        return null;
    } catch (e) {
        return e.message;
    }
}
