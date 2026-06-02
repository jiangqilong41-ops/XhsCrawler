/**
 * 企业分析报告渲染组件
 * 负责将JSON数据渲染为HTML，前端完全控制样式
 */

const EnterpriseReportRenderer = {
    name: 'EnterpriseReportRenderer',
    props: {
        reportData: {
            type: Object,
            required: true
        }
    },
    template: `
        <div class="enterprise-report">
            <!-- 一、企业综合画像 -->
            <section class="report-section">
                <h2 class="section-title">一、企业综合画像</h2>
                <p v-if="reportData.profile_summary" class="section-summary">{{ reportData.profile_summary }}</p>
                
                <!-- 1.1 基本信息 -->
                <div class="subsection">
                    <h3 class="subsection-title">1.1 基本信息</h3>
                    <div class="info-grid">
                        <div class="info-item">
                            <span class="info-label">企业名称:</span>
                            <span class="info-value">{{ reportData.basic_info?.enterprise_name || '-' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">信用代码:</span>
                            <span class="info-value">{{ reportData.basic_info?.credit_code || '-' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">成立日期:</span>
                            <span class="info-value">{{ reportData.basic_info?.establish_date || '-' }}{{ reportData.basic_info?.operation_years ? '（运营' + reportData.basic_info.operation_years + '年）' : '' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">注册地:</span>
                            <span class="info-value">{{ [reportData.basic_info?.province, reportData.basic_info?.city, reportData.basic_info?.district].filter(Boolean).join('、') || '-' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">法定代表人:</span>
                            <span class="info-value">{{ reportData.basic_info?.legal_person || '-' }}</span>
                        </div>
                        <div class="info-item" v-if="reportData.basic_info?.contact_person">
                            <span class="info-label">联系人:</span>
                            <span class="info-value">{{ reportData.basic_info.contact_person }}</span>
                        </div>
                    </div>
                </div>

                <!-- 1.2 业务领域 -->
                <div class="subsection">
                    <h3 class="subsection-title">1.2 业务领域</h3>
                    <div class="info-grid">
                        <div class="info-item">
                            <span class="info-label">行业分类:</span>
                            <span class="info-value">{{ [reportData.business_field?.industry_code, reportData.business_field?.industry_name].filter(Boolean).join(' ') || '-' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">细分行业:</span>
                            <span class="info-value">{{ [reportData.business_field?.sub_industry_code, reportData.business_field?.sub_industry_name].filter(Boolean).join(' ') || '-' }}</span>
                        </div>
                        <div class="info-item">
                            <span class="info-label">主营产品:</span>
                            <span class="info-value">{{ reportData.business_field?.main_products || '-' }}</span>
                        </div>
                    </div>
                    <p v-if="reportData.business_field?.product_revenue_desc" class="description-text">
                        {{ reportData.business_field?.product_revenue_desc }}
                    </p>
                </div>
            </section>

            <!-- 二、财务健康度评估 -->
            <section v-if="reportData.financial_data || reportData.financial_evaluation" class="report-section">
                <h2 class="section-title">二、财务健康度评估</h2>
                <p v-if="reportData.financial_summary" class="section-summary">{{ reportData.financial_summary }}</p>
                
                <!-- 2.1 三年财务数据 -->
                <div v-if="reportData.financial_data" class="subsection">
                    <h3 class="subsection-title">2.1 三年财务数据</h3>
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>指标</th>
                                <th>{{ reportData.financial_data.year1 }}</th>
                                <th>{{ reportData.financial_data.year2 }}</th>
                                <th>{{ reportData.financial_data.year3 }}</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="row in reportData.financial_data.rows" :key="row.metric">
                                <td class="metric-name">{{ row.metric }}</td>
                                <td>{{ row.year1_value || '-' }}</td>
                                <td>{{ row.year2_value || '-' }}</td>
                                <td>{{ row.year3_value || '-' }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <!-- 2.2 财务评价 -->
                <div v-if="reportData.financial_evaluation" class="subsection">
                    <h3 class="subsection-title">2.2 财务评价</h3>
                    
                    <div v-if="reportData.financial_evaluation.advantages && reportData.financial_evaluation.advantages.length" class="evaluation-block">
                        <h4 class="evaluation-title advantages-title">优势指标:</h4>
                        <p v-for="(adv, index) in reportData.financial_evaluation.advantages" :key="'adv-'+index" class="evaluation-item">
                            {{ adv }}
                        </p>
                    </div>
                    
                    <div v-if="reportData.financial_evaluation.risks && reportData.financial_evaluation.risks.length" class="evaluation-block">
                        <h4 class="evaluation-title risks-title">风险预警:</h4>
                        <p v-for="(risk, index) in reportData.financial_evaluation.risks" :key="'risk-'+index" class="evaluation-item">
                            {{ risk }}
                        </p>
                    </div>
                </div>
            </section>

            <!-- 三、创新能力 -->
            <section v-if="reportData.patent_info || reportData.tech_directions" class="report-section">
                <h2 class="section-title">三、创新能力</h2>
                <p v-if="reportData.innovation_summary" class="section-summary">{{ reportData.innovation_summary }}</p>
                
                <!-- 3.1 知识产权统计 -->
                <div v-if="reportData.patent_info" class="subsection">
                    <h3 class="subsection-title">3.1 知识产权统计</h3>
                    <div class="info-grid" style="display: flex; gap: 1.5rem; flex-wrap: wrap;">
                        <div class="info-item" style="display: inline-flex; padding: 0.375rem 0; gap: 0.5rem; flex: 0 0 auto;">
                            <span class="info-label">有效专利:</span>
                            <span class="info-value">{{ reportData.patent_info.total }}项（发明{{ reportData.patent_info.invention }}项，实用新型{{ reportData.patent_info.utility }}项）</span>
                        </div>
                        <div class="info-item" style="display: inline-flex; padding: 0.375rem 0; gap: 0.5rem; flex: 0 0 auto;">
                            <span class="info-label">软件著作权:</span>
                            <span class="info-value">{{ reportData.patent_info.software_copyright || 0 }}项</span>
                        </div>
                    </div>
                </div>

                <!-- 3.2 核心技术 -->
                <div v-if="reportData.tech_directions && reportData.tech_directions.length" class="subsection">
                    <h3 class="subsection-title">3.2 核心技术</h3>
                    <div v-for="(tech, index) in reportData.tech_directions" :key="'tech-'+index" class="tech-direction">
                        <h4 class="tech-name">{{ tech.name }}</h4>
                        <p class="tech-desc">{{ tech.description }}</p>
                        <p v-if="tech.representative_patent" class="tech-patent">代表专利：{{ tech.representative_patent }}</p>
                    </div>
                </div>
            </section>

            <!-- 四、市场竞争力 -->
            <section v-if="reportData.market_data || reportData.market_summary" class="report-section">
                <h2 class="section-title">四、市场竞争力</h2>
                <p v-if="reportData.market_summary" class="section-summary">{{ reportData.market_summary }}</p>
                
                <!-- 4.1 市场数据 -->
                <div v-if="reportData.market_data" class="subsection">
                    <h3 class="subsection-title">4.1 市场数据</h3>
                    <div class="info-grid">
                        <div v-if="reportData.market_data.tender_total" class="info-item">
                            <span class="info-label">招投标总额:</span>
                            <span class="info-value">{{ reportData.market_data.tender_total }}万元</span>
                        </div>
                        <div v-if="reportData.market_data.national_market_share" class="info-item">
                            <span class="info-label">国内市场占有率:</span>
                            <span class="info-value">{{ reportData.market_data.national_market_share }}%</span>
                        </div>
                        <div v-if="reportData.market_data.international_market_share" class="info-item">
                            <span class="info-label">国际市场占有率:</span>
                            <span class="info-value">{{ reportData.market_data.international_market_share }}%</span>
                        </div>
                        <div v-if="reportData.market_data.main_product_export" class="info-item">
                            <span class="info-label">主导产品出口额:</span>
                            <span class="info-value">{{ reportData.market_data.main_product_export }}万元</span>
                        </div>
                    </div>
                </div>
                
                <!-- 4.2 主要客户 -->
                <div v-if="reportData.market_data?.customers && reportData.market_data.customers.length" class="subsection">
                    <h3 class="subsection-title">4.2 主要客户</h3>
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>序号</th>
                                <th>客户名称</th>
                                <th>销售占比</th>
                                <th>销售金额（万元）</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="(cust, index) in reportData.market_data.customers" :key="'cust-'+index">
                                <td>{{ index + 1 }}</td>
                                <td>{{ cust.name }}</td>
                                <td>{{ cust.sales_ratio ? cust.sales_ratio + '%' : '-' }}</td>
                                <td>{{ cust.sales_amount || '-' }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
                
                <!-- 4.3 主要供应商 -->
                <div v-if="reportData.market_data?.suppliers && reportData.market_data.suppliers.length" class="subsection">
                    <h3 class="subsection-title">4.3 主要供应商</h3>
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>序号</th>
                                <th>供应商名称</th>
                                <th>采购占比</th>
                                <th>采购金额（万元）</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="(supp, index) in reportData.market_data.suppliers" :key="'supp-'+index">
                                <td>{{ index + 1 }}</td>
                                <td>{{ supp.name }}</td>
                                <td>{{ supp.purchase_ratio ? supp.purchase_ratio + '%' : '-' }}</td>
                                <td>{{ supp.purchase_amount || '-' }}</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </section>

            <!-- 五、荣誉资质 -->
            <section v-if="reportData.honors && reportData.honors.length" class="report-section">
                <h2 class="section-title">五、荣誉资质</h2>
                <p v-if="reportData.qualification_summary" class="section-summary">{{ reportData.qualification_summary }}</p>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>序号</th>
                            <th>荣誉名称</th>
                            <th>级别</th>
                            <th>有效期</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr v-for="(honor, index) in reportData.honors" :key="'honor-'+index">
                            <td>{{ index + 1 }}</td>
                            <td>{{ honor.name }}</td>
                            <td>{{ honor.level }}</td>
                            <td>{{ honor.valid_period || '-' }}</td>
                        </tr>
                    </tbody>
                </table>
            </section>

            <!-- 六、同行竞争分析 -->
            <section v-if="reportData.competitor_analysis" class="report-section">
                <h2 class="section-title">六、同行竞争分析</h2>

                <!-- 6.1 竞争对手概览 -->
                <div v-if="reportData.competitor_analysis?.competitors && reportData.competitor_analysis.competitors.length" class="subsection">
                    <h3 class="subsection-title">6.1 竞争对手概览（{{ reportData.competitor_analysis.competitors.length }} 家同行企业）</h3>
                    
                    <!-- 竞争对手列表 -->
                    <div v-for="(comp, index) in reportData.competitor_analysis.competitors" :key="'comp-'+index" style="margin-bottom: 0.75rem; padding-bottom: 0.75rem; border-bottom: 1px solid #f1f5f9;">
                        <!-- 企业名称 -->
                        <h4 style="font-size: 0.75rem; font-weight: 600; color: #64748b; margin-bottom: 0.25rem;">
                            {{ index + 1 }}. {{ comp.enterprise_name }}
                        </h4>
                        
                        <!-- 基本信息 -->
                        <div class="info-grid">
                            <div class="info-item">
                                <span class="info-label">行业领域:</span>
                                <span class="info-value">{{ comp.industry || '-' }}</span>
                            </div>
                            <div class="info-item">
                                <span class="info-label">主营产品:</span>
                                <span class="info-value">{{ comp.main_product || '-' }}</span>
                            </div>
                            <div class="info-item">
                                <span class="info-label">有效专利:</span>
                                <span class="info-value">{{ comp.patent_count?.total || 0 }}项（发明{{ comp.patent_count?.invention || 0 }}项）</span>
                            </div>
                            <div v-if="comp.finance?.revenue" class="info-item">
                                <span class="info-label">营业收入:</span>
                                <span class="info-value">{{ comp.finance.revenue }}万元</span>
                            </div>
                        </div>
                        
                        <!-- 荣誉资质列表 -->
                        <div v-if="comp.honors && comp.honors.length" style="margin-top: 0.25rem;">
                            <span class="info-label" style="font-size: 0.75rem; color: #94a3b8;">荣誉资质：</span>
                            <span class="info-value" style="font-size: 0.75rem; color: #94a3b8;">{{ comp.honors.map(h => h.honor_name).join('、') }}</span>
                        </div>
                    </div>
                </div>
                
                
                <!-- 没有竞争对手时的提示 -->
                <div v-else-if="!reportData.competitor_analysis?.competitors || reportData.competitor_analysis.competitors.length === 0" class="description-text" style="background: #f8fafc; padding: 1rem; border-radius: 0.5rem;">
                    {{ reportData.competitor_analysis?.summary || '暂未识别到同行竞争企业' }}
                </div>
            </section>

            <!-- 七、申报项目可行性分析 -->
            <section v-if="reportData.project_feasibility && reportData.project_feasibility.projects && reportData.project_feasibility.projects.length" class="report-section">
                <h2 class="section-title">七、申报项目可行性分析</h2>
                
                <!-- 项目列表 -->
                <div v-for="(project, index) in reportData.project_feasibility.projects" :key="'project-'+index" class="subsection" style="margin-bottom: 1rem; padding-bottom: 1rem; border-bottom: 1px solid #f1f5f9;">
                    <!-- 项目标题 -->
                    <div style="margin-bottom: 0.5rem;">
                        <h3 class="subsection-title" style="margin: 0; display: inline; font-size: 0.75rem; font-weight: 600; color: #64748b;">{{ project.project_name }}（{{ project.project_type }}）</h3>
                        <span :class="['recommendation-badge', getRecommendationClass(project.recommend_level)]" style="margin-left: 0.5rem;">
                            {{ project.recommend_level }}
                        </span>
                    </div>
                    
                    <!-- 荣誉状态 -->
                    <div v-if="project.honor_status && project.honor_status.status !== '未获得'" style="margin-bottom: 0.5rem; padding: 0.375rem 0; font-size: 0.75rem; color: #94a3b8;">
                        <strong>荣誉状态：</strong>{{ project.honor_status.honor_name }} - {{ project.honor_status.status }}
                        <span v-if="project.honor_status.valid_to">（有效期至：{{ project.honor_status.valid_to }}）</span>
                    </div>
                    
                    <!-- 条件列表 - 改为类似基本信息的布局 -->
                    <div style="margin: 0.5rem 0;">
                        <div v-for="(cond, condIndex) in project.conditions" :key="'cond-'+condIndex" class="info-item" style="display: grid; grid-template-columns: 20px 1fr auto; padding: 0.25rem 0; gap: 0.5rem; align-items: start;">
                            <span style="font-size: 0.75rem; color: #94a3b8;">{{ cond.symbol }}</span>
                            <span class="info-label">{{ cond.name }}</span>
                            <span class="info-value" style="text-align: right;">{{ cond.value }}</span>
                        </div>
                    </div>
                    
                    <!-- 条件统计 -->
                    <div style="margin-top: 0.5rem; display: flex; gap: 1.5rem; flex-wrap: wrap; font-size: 0.75rem; color: #94a3b8;">
                        <span>符合条件：{{ project.passed_count }}/{{ project.total_count }}</span>
                        <span>符合率：{{ project.pass_rate }}%</span>
                        <span>有效期：{{ project.valid_years }}年</span>
                    </div>
                </div>
            </section>
        </div>
    `,
    methods: {
        getRecommendationClass(level) {
            const map = {
                '强烈推荐': 'strongly-recommended',
                '推荐': 'recommended',
                '条件性推荐': 'conditional',
                '暂不推荐': 'not-recommended'
            };
            return map[level] || 'recommended';
        },
        hasNotes(conditions) {
            return conditions && conditions.some(c => c.note && c.note.trim() !== '');
        },
        formatMarkdown(text) {
            if (!text) return '';
            // 先转义 HTML，防止 XSS 攻击
            const escapeHtml = (str) => {
                const div = document.createElement('div');
                div.textContent = str;
                return div.innerHTML;
            };
            const escaped = escapeHtml(text);
            // 再应用 Markdown 格式化：**text** -> <strong>text</strong>，\n -> <br>
            return escaped
                .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
                .replace(/\n/g, '<br>');
        }
    }
};
