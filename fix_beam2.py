# Fix XR guard + strict beam loop.
from pathlib import Path

p = Path('main_new_beam.py')
t = p.read_text(encoding='utf-8')

# 1) loose: XR append 前补守卫注释与 if XR_FALLBACK_ON
old1 = """                                for item in new_mol_dict_loose.get("selected", []):
                                    if item.get("success"):
                                        generated_drug_loose.append(item.get("new_smiles"))
                                generated_drug_loose.append(XR_loose)"""
new1 = """                                for item in new_mol_dict_loose.get("selected", []):
                                    if item.get("success"):
                                        generated_drug_loose.append(item.get("new_smiles"))
                            # XR 候选兜底：检索命中的参考分子直接进候选池，由评估器严格判定
                            if XR_FALLBACK_ON:
                                generated_drug_loose.append(XR_loose)"""
assert t.count(old1) == 1, t.count(old1)
t = t.replace(old1, new1)

# 2) strict: 编辑块包 for 循环
old2 = """                            if S0_strict is None or Chem.MolFromSmiles(S0_strict) is None:
                                S0_strict = input_drug  # 上轮无有效生成：以输入分子为编辑起点
                            if len(target_prop_lst) == 1:
                                target_prop, target_direc = target_prop_lst[0], target_direc_lst[0]
                                rb_single = rulebanks_this_mol[target_prop]
                                # 选规则
                                sel_rules_strict = select_rules_for_prompt(Chem.MolFromSmiles(S0_strict), Chem.MolFromSmiles(XR_strict),
                                                                           rb_single["rules"], target_prop, target_direc, llm, 5)
                                new_mol_dict_strict = apply_rules_from_cot(S0_strict, sel_rules_strict, llm)
                            else:
                                if task == 207:
                                    multi_rb_strict = build_multiobjective_rulebank_for_round(llm, S0_strict, XR_strict, rulebanks_this_mol,
                                                                                              target_prop_lst, target_direc_lst, 10, 5, True)
                                else:
                                    multi_rb_strict = build_multiobjective_rulebank_for_round(llm, S0_strict, XR_strict, rulebanks_this_mol,
                                                                                              target_prop_lst, target_direc_lst, 10, 5)
                                new_mol_dict_strict = apply_rules_from_cot(S0_strict, multi_rb_strict, llm)

                            print(f"(strict)筛选出的规则库（仅返回edit_op和rationale字段）和新分子\\n{json.dumps(new_mol_dict_strict, ensure_ascii=False)}")
                            print(f"【rulebank】{new_mol_dict_strict}", file=logf_strict)

                            for item in new_mol_dict_strict.get("selected", []):
                                if item.get("success"):
                                    generated_drug_strict.append(item.get("new_smiles"))
                            # XR 候选兜底：检索命中的参考分子直接进候选池，由评估器严格判定
                            if XR_FALLBACK_ON:
                                generated_drug_strict.append(XR_strict)"""
new2 = """                            if S0_strict is None or Chem.MolFromSmiles(S0_strict) is None:
                                S0_strict = input_drug  # 上轮无有效生成：以输入分子为编辑起点
                            for S0_strict in S0_list_strict:
                                if len(target_prop_lst) == 1:
                                    target_prop, target_direc = target_prop_lst[0], target_direc_lst[0]
                                    rb_single = rulebanks_this_mol[target_prop]
                                    # 选规则
                                    sel_rules_strict = select_rules_for_prompt(Chem.MolFromSmiles(S0_strict), Chem.MolFromSmiles(XR_strict),
                                                                               rb_single["rules"], target_prop, target_direc, llm, 5)
                                    new_mol_dict_strict = apply_rules_from_cot(S0_strict, sel_rules_strict, llm)
                                else:
                                    if task == 207:
                                        multi_rb_strict = build_multiobjective_rulebank_for_round(llm, S0_strict, XR_strict, rulebanks_this_mol,
                                                                                                  target_prop_lst, target_direc_lst, 10, 5, True)
                                    else:
                                        multi_rb_strict = build_multiobjective_rulebank_for_round(llm, S0_strict, XR_strict, rulebanks_this_mol,
                                                                                                  target_prop_lst, target_direc_lst, 10, 5)
                                    new_mol_dict_strict = apply_rules_from_cot(S0_strict, multi_rb_strict, llm)

                                print(f"(strict)筛选出的规则库（仅返回edit_op和rationale字段）和新分子\\n{json.dumps(new_mol_dict_strict, ensure_ascii=False)}")
                                print(f"【rulebank】{new_mol_dict_strict}", file=logf_strict)

                                for item in new_mol_dict_strict.get("selected", []):
                                    if item.get("success"):
                                        generated_drug_strict.append(item.get("new_smiles"))
                            # XR 候选兜底：检索命中的参考分子直接进候选池，由评估器严格判定
                            if XR_FALLBACK_ON:
                                generated_drug_strict.append(XR_strict)"""
assert t.count(old2) == 1, t.count(old2)
t = t.replace(old2, new2)

p.write_text(t, encoding='utf-8')
print('strict loop + XR guard fixed')
