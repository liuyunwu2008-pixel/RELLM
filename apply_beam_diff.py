# Apply P2 beam-width diff to the main pipeline copy.
from pathlib import Path

p = Path('main_new_beam.py')
t = p.read_text(encoding='utf-8')

def rep(old, new, name):
    global t
    assert t.count(old) == 1, (name, t.count(old))
    t = t.replace(old, new)

# 1) 全局 BEAM_WIDTH
rep("""    drug_type, task, seed, llm_type, fix_mol, C = \\
        'molecule', args['task'], args['seed'], args['conversational_LLM'], args['fix_mol'], args['C']""",
    """    BEAM_WIDTH = int(args.get('beam', 1))
    drug_type, task, seed, llm_type, fix_mol, C = \\
        'molecule', args['task'], args['seed'], args['conversational_LLM'], args['fix_mol'], args['C']""",
    'beam_width')

rep("""    parser.add_argument('--fix_mol', required=False, type=str, default="false", help='"false"评估全部候选并选最优；int 则固定取第 fix_mol 个候选')""",
    """    parser.add_argument('--fix_mol', required=False, type=str, default="false", help='"false"评估全部候选并选最优；int 则固定取第 fix_mol 个候选')
    parser.add_argument('--beam', required=False, type=int, default=1, help='P2 beam width: continuation states kept after a failed round (1 = original behavior)')""",
    'arg_beam')

# 2) 失败轮写 beam 列表
rep("""                            else:
                                ColorText.print(f"[{constr}] round {round_index} ReDF 返回有效 XR，进入下一轮", ColorText.CYAN)
                                # 进入下一轮""",
    """                            else:
                                ColorText.print(f"[{constr}] round {round_index} ReDF 返回有效 XR，进入下一轮", ColorText.CYAN)
                                # P2 束宽：从本轮全部生成候选中按方向进展取 top-K，供下一轮多分支延续
                                if len(target_prop_lst) == 1 and BEAM_WIDTH > 1:
                                    beam_list = []
                                    for cand in generated_list:
                                        if cand is None or Chem.MolFromSmiles(cand) is None:
                                            continue
                                        try:
                                            _, delta = evaluate(input_drug, cand, task, constr)
                                            if delta is None:
                                                continue
                                            d = float(delta)
                                            sign = 1.0 if target_direc_lst[0] == 'increase' else -1.0
                                            beam_list.append((abs(d) if sign * d > 0 else -abs(d), cand))
                                        except Exception:
                                            continue
                                    beam_list.sort(reverse=True)
                                    record[input_drug]['retrieval_conversation'][round_index + 1]['beam_candidates'] = \\
                                        [c for _, c in beam_list[:BEAM_WIDTH]]
                                # 进入下一轮""",
    'beam_write')

# 3) loose S0 展开
rep("""                    if "loose" in active_constraints:
                        S0_loose = record_loose[input_drug]['retrieval_conversation'][round_index].get('generated_drug')
                        XR_loose = closest_drug_l
                        ColorText.print(f"---(loose)使用上轮ReDF的结果，XR：{XR_loose}", ColorText.PURPLE)

                        if XR_loose is not None:""",
    """                    if "loose" in active_constraints:
                        S0_loose = record_loose[input_drug]['retrieval_conversation'][round_index].get('generated_drug')
                        beam_list_loose = record_loose[input_drug]['retrieval_conversation'][round_index].get('beam_candidates') or []
                        S0_list_loose = beam_list_loose if (BEAM_WIDTH > 1 and beam_list_loose) else ([S0_loose] if S0_loose else [])
                        XR_loose = closest_drug_l
                        ColorText.print(f"---(loose)使用上轮ReDF的结果，XR：{XR_loose}", ColorText.PURPLE)

                        if XR_loose is not None:""",
    'loose_s0')

rep("""                            if len(target_prop_lst) == 1:
                                # 单属性：保持原来的 select_rules_for_prompt 流程
                                target_prop, target_direc = target_prop_lst[0], target_direc_lst[0]
                                rb_single = rulebanks_this_mol[target_prop]
                                sel_rules_loose = select_rules_for_prompt(Chem.MolFromSmiles(S0_loose), Chem.MolFromSmiles(XR_loose),
                                                                          rb_single["rules"], target_prop, target_direc, llm, 5)
                                new_mol_dict_loose = apply_rules_from_cot(S0_loose, sel_rules_loose, llm)
                            else:
                                # 多属性：用 build_multiobjective_rulebank_for_round 聚合二轮规则
                                if task == 207:
                                    multi_rb_loose = build_multiobjective_rulebank_for_round(llm, S0_loose, XR_loose, rulebanks_this_mol,
                                                                                             target_prop_lst, target_direc_lst, 10, 5, True)
                                else:
                                    multi_rb_loose = build_multiobjective_rulebank_for_round(llm, S0_loose, XR_loose, rulebanks_this_mol,
                                                                                             target_prop_lst, target_direc_lst, 10, 5)
                                new_mol_dict_loose = apply_rules_from_cot(S0_loose, multi_rb_loose, llm)

                            print(f"(loose)筛选出的规则库（仅返回edit_op和rationale字段）和新分子\\n{json.dumps(new_mol_dict_loose, ensure_ascii=False)}")
                            print(f"【rulebank】{new_mol_dict_loose}", file=logf_loose)

                            for item in new_mol_dict_loose.get("selected", []):
                                if item.get("success"):
                                    generated_drug_loose.append(item.get("new_smiles"))
                            # XR 候选兜底：检索命中的参考分子直接进候选池，由评估器严格判定
                            # （与原论文 pre-query 检索命中提前成功机制同构）
                            if XR_FALLBACK_ON:
                                generated_drug_loose.append(XR_loose)
                        else:
                            ColorText.print("[loose] 本轮无XR，跳过规则筛选", ColorText.PURPLE)""",
    """                            for S0_loose in S0_list_loose:
                                if len(target_prop_lst) == 1:
                                    # 单属性：保持原来的 select_rules_for_prompt 流程
                                    target_prop, target_direc = target_prop_lst[0], target_direc_lst[0]
                                    rb_single = rulebanks_this_mol[target_prop]
                                    sel_rules_loose = select_rules_for_prompt(Chem.MolFromSmiles(S0_loose), Chem.MolFromSmiles(XR_loose),
                                                                              rb_single["rules"], target_prop, target_direc, llm, 5)
                                    new_mol_dict_loose = apply_rules_from_cot(S0_loose, sel_rules_loose, llm)
                                else:
                                    # 多属性：用 build_multiobjective_rulebank_for_round 聚合二轮规则
                                    if task == 207:
                                        multi_rb_loose = build_multiobjective_rulebank_for_round(llm, S0_loose, XR_loose, rulebanks_this_mol,
                                                                                                 target_prop_lst, target_direc_lst, 10, 5, True)
                                    else:
                                        multi_rb_loose = build_multiobjective_rulebank_for_round(llm, S0_loose, XR_loose, rulebanks_this_mol,
                                                                                                 target_prop_lst, target_direc_lst, 10, 5)
                                    new_mol_dict_loose = apply_rules_from_cot(S0_loose, multi_rb_loose, llm)

                                print(f"(loose)筛选出的规则库（仅返回edit_op和rationale字段）和新分子\\n{json.dumps(new_mol_dict_loose, ensure_ascii=False)}")
                                print(f"【rulebank】{new_mol_dict_loose}", file=logf_loose)

                                for item in new_mol_dict_loose.get("selected", []):
                                    if item.get("success"):
                                        generated_drug_loose.append(item.get("new_smiles"))
                            # XR 候选兜底：检索命中的参考分子直接进候选池，由评估器严格判定
                            # （与原论文 pre-query 检索命中提前成功机制同构）
                            if XR_FALLBACK_ON:
                                generated_drug_loose.append(XR_loose)
                        else:
                            ColorText.print("[loose] 本轮无XR，跳过规则筛选", ColorText.PURPLE)""",
    'loose_loop')

# 4) strict S0 展开
rep("""                    if "strict" in active_constraints:
                        S0_strict = record_strict[input_drug]['retrieval_conversation'][round_index].get('generated_drug')
                        XR_strict = closest_drug_s
                        ColorText.print(f"---(strict)使用上轮ReDF的结果，XR：{XR_strict}", ColorText.PURPLE)

                        if XR_strict is not None:""",
    """                    if "strict" in active_constraints:
                        S0_strict = record_strict[input_drug]['retrieval_conversation'][round_index].get('generated_drug')
                        beam_list_strict = record_strict[input_drug]['retrieval_conversation'][round_index].get('beam_candidates') or []
                        S0_list_strict = beam_list_strict if (BEAM_WIDTH > 1 and beam_list_strict) else ([S0_strict] if S0_strict else [])
                        XR_strict = closest_drug_s
                        ColorText.print(f"---(strict)使用上轮ReDF的结果，XR：{XR_strict}", ColorText.PURPLE)

                        if XR_strict is not None:""",
    'strict_s0')

rep("""                            if len(target_prop_lst) == 1:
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
                                generated_drug_strict.append(XR_strict)
                        else:
                            ColorText.print("[strict] 本轮无XR，跳过规则筛选", ColorText.PURPLE)""",
    """                            for S0_strict in S0_list_strict:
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
                                generated_drug_strict.append(XR_strict)
                        else:
                            ColorText.print("[strict] 本轮无XR，跳过规则筛选", ColorText.PURPLE)""",
    'strict_loop')

p.write_text(t, encoding='utf-8')
print('main-pipeline beam diff applied')
