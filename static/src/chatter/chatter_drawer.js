/** @odoo-module **/

import { signal } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { append, createElement, setAttributes } from "@web/core/utils/xml";
import { FormCompiler } from "@web/views/form/form_compiler";
import { FormRenderer } from "@web/views/form/form_renderer";

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.lcUi = useService("lc_ui");
        this.lcChatterOpen = signal(!this.lcUi.chatterDefaultHidden);
    },

    toggleLcChatter() {
        this.lcChatterOpen.set(!this.lcChatterOpen());
    },
});

patch(FormCompiler.prototype, {
    compile(node, params) {
        const res = super.compile(node, params);
        const chatterContainerHookXml = res.querySelector(
            ".o-mail-Form-chatter:not(.o-isInFormSheetBg)"
        );
        if (!chatterContainerHookXml) {
            return res;
        }
        const formSheetBgXml = res.querySelector(".o_form_sheet_bg");
        const parentXml = formSheetBgXml && formSheetBgXml.parentNode;
        if (!parentXml) {
            return res;
        }

        setAttributes(chatterContainerHookXml, {
            "t-att-class":
                "{ 'o_lc_chatter_collapsed': !__comp__.lcChatterOpen(), 'o_lc_chatter_expanded': __comp__.lcChatterOpen() }",
        });

        const handleBtn = createElement("button");
        handleBtn.classList.add(
            "o_lc_chatter_handle",
            "btn",
            "btn-light",
            "border",
            "shadow-sm",
            "d-print-none"
        );
        setAttributes(handleBtn, {
            type: "button",
            "t-if": "!__comp__.env.inDialog",
            "t-on-click": "() => __comp__.toggleLcChatter()",
            "t-att-title":
                "__comp__.lcChatterOpen() ? 'Hide Chatter' : 'Show Chatter & Logs'",
            "t-att-class": "{ 'o_lc_chatter_handle_open': __comp__.lcChatterOpen() }",
        });

        const arrowIcon = createElement("i");
        setAttributes(arrowIcon, {
            "t-attf-class":
                "fa {{ __comp__.lcChatterOpen() ? 'fa-chevron-right' : 'fa-chevron-left' }}",
        });
        append(handleBtn, arrowIcon);

        const chatIcon = createElement("i");
        chatIcon.classList.add("fa", "fa-comments-o", "o_lc_chatter_handle_icon");
        setAttributes(chatIcon, {
            "t-if": "!__comp__.lcChatterOpen()",
        });
        append(handleBtn, chatIcon);

        append(parentXml, handleBtn);
        return res;
    },
});
