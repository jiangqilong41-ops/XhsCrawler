// 顶部导航公用组件
const HeaderComponent = {
    template: `
        <header class="bg-white border-b border-gray-200 shadow-sm sticky top-0 z-50" id="navbar">
            <div class="max-w-full mx-auto px-2 sm:px-4 lg:px-5">
                <div class="flex items-center justify-between h-16">
                    <!-- 左侧品牌标识 -->
                    <div class="flex items-center">
                        <!-- 移动端汉堡菜单按钮：小于1280px显示 -->
                        <button 
                            v-show="isMobileView"
                            @click="toggleMobileMenu"
                            class="text-gray-600 hover:bg-gray-100 p-2 rounded-lg transition-colors mr-3"
                        >
                            <i class="fas fa-bars text-2xl text-blue-600"></i>
                        </button>
                        
                        <!-- 品牌图标：1280px及以上显示 -->
                        <i v-show="isDesktopView" class="fas fa-chart-line text-2xl text-blue-600 mr-3"></i>
                        <span class="text-lg font-semibold text-gray-800">MediaCrawler</span>
                    </div>
                    
                    <!-- 导航链接 - PC版：1280px及以上显示 -->
                    <nav v-show="isDesktopView" class="flex items-center space-x-2">
                        <template v-for="navItem in navigationItems" :key="navItem.key">
                            <!-- 有子菜单的项 -->
                            <div v-if="navItem.children && navItem.children.length > 0" class="relative" @click.stop>
                                <button 
                                    @click="toggleDropdownNav(navItem.key)"
                                    :class="[
                                        'flex items-center space-x-2 px-4 py-2 rounded-lg transition-all duration-200',
                                        isNavActive(navItem) || activeDropdownNav === navItem.key
                                            ? 'text-blue-600 font-medium' 
                                            : 'text-gray-600 hover:text-gray-800'
                                    ]"
                                >
                                    <i :class="navItem.icon + ' text-sm'"></i>
                                    <span class="text-sm font-medium">{{ navItem.label }}</span>
                                    <i :class="['fas text-xs transition-transform duration-200 ml-1', activeDropdownNav === navItem.key ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
                                </button>
                                
                                <!-- 子菜单下拉层 -->
                                <div 
                                    v-if="activeDropdownNav === navItem.key"
                                    class="absolute left-0 top-full mt-1 w-40 bg-white rounded-lg shadow-lg border border-gray-100 py-1 z-[200]"
                                >
                                    <button 
                                        v-for="child in navItem.children"
                                        :key="child.key"
                                        @click="setActiveNav(child.key)"
                                        :class="[
                                            'flex items-center gap-3 w-full px-4 py-2.5 text-sm transition-colors',
                                            currentActiveNav === child.key
                                                ? 'text-blue-600 bg-blue-50/50 font-medium'
                                                : 'text-gray-700 hover:bg-gray-50'
                                        ]"
                                    >
                                        <i :class="child.icon + ' w-4 text-center'"></i>
                                        <span>{{ child.label }}</span>
                                    </button>
                                </div>
                            </div>
                            
                            <!-- 无子菜单的普通项 -->
                            <button 
                                v-else
                                @click="setActiveNav(navItem.key)"
                                :class="[
                                    'flex items-center space-x-2 px-4 py-2 rounded-lg transition-all duration-200',
                                    currentActiveNav === navItem.key 
                                        ? 'text-blue-600 font-medium' 
                                        : 'text-gray-600 hover:text-gray-800'
                                ]"
                            >
                                <i :class="navItem.icon + ' text-sm'"></i>
                                <span class="text-sm font-medium">{{ navItem.label }}</span>
                            </button>
                        </template>
                    </nav>
                    
                    <!-- 用户区域 - 移动版和电脑版共用 -->
                    <div class="relative" @click.stop>
                        <button 
                            @click="isDesktopView && toggleUserDropdown()"
                            :class="[
                                'flex items-center space-x-3 px-3 py-2 rounded-lg transition-colors',
                                isDesktopView ? 'hover:bg-gray-100 cursor-pointer' : 'cursor-default'
                            ]"
                        >
                            <!-- 用户头像 -->
                            <div class="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center">
                                <i class="fa fa-user text-blue-600 text-sm"></i>
                            </div>
                            
                            <!-- 用户信息 -->
                            <div class="block text-left">
                                <span class="block text-sm font-medium text-gray-800">{{ userDisplayName }}</span>
                                <span class="block text-xs text-gray-500">{{ userDisplayInfo.userType }}</span>
                            </div>
                            
                            <!-- 下拉箭头 - 仅PC端显示 -->
                            <i v-if="isDesktopView" :class="['fas text-gray-400 text-xs transition-transform duration-200', isUserDropdownOpen ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
                        </button>
                        
                        <!-- 个人中心下拉菜单 (仅PC端显示) -->
                        <div 
                            v-if="isDesktopView && isUserDropdownOpen"
                            class="absolute right-0 top-full mt-1 w-48 bg-white rounded-lg shadow-lg border border-gray-100 py-1 z-[200]"
                        >
                            <!-- 个人资料 -->
                            <button 
                                @click="handleDropdownItem('profile')"
                                class="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
                            >
                                <i class="fas fa-user-circle text-gray-400 w-4 text-center"></i>
                                <span>个人资料</span>
                            </button>

                            <!-- 修改密码 -->
                            <button 
                                @click="handleDropdownItem('change-password')"
                                class="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
                            >
                                <i class="fas fa-key text-gray-400 w-4 text-center"></i>
                                <span>修改密码</span>
                            </button>
                            
                            <!-- 分割线 -->
                            <div class="border-t border-gray-100 my-1"></div>
                            
                            <!-- 退出登录 -->
                            <button 
                                @click="handleDropdownItem('logout')"
                                class="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-red-600 hover:bg-red-50 transition-colors"
                            >
                                <i class="fas fa-sign-out-alt w-4 text-center"></i>
                                <span>退出登录</span>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </header>
        
        <!-- 移动端侧边栏遮罩层 -->
        <div 
            v-if="isMobileMenuOpen"
            class="fixed inset-0 bg-black/50 z-[60] backdrop-blur-sm w-full h-full"
            @click="closeMobileMenu"
        ></div>
        
        <!-- 移动端侧边栏 -->
        <div 
            :class="[
                'fixed top-0 left-0 h-full w-64 bg-white shadow-xl transition-all duration-300 ease-in-out z-[70] rounded-r-2xl overflow-hidden flex flex-col',
                isMobileMenuOpen 
                    ? 'transform translate-x-0' 
                    : 'transform -translate-x-full'
            ]"
            @click.stop
        >
            <!-- 侧边栏头部 - 关闭按钮 -->
            <div class="flex items-center justify-between p-4 border-b border-gray-200 bg-gradient-to-r from-blue-50 to-indigo-50 rounded-tr-2xl">
                <h3 class="flex items-center gap-2 text-lg font-semibold text-gray-800 m-0">
                    <div class="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center text-blue-600 text-sm hidden lg:flex">
                        <i class="fas fa-chart-line"></i>
                    </div>
                    导航菜单
                </h3>
                <button 
                    @click="closeMobileMenu"
                    class="text-gray-500 hover:text-gray-700 p-2 rounded-lg transition-colors hover:bg-gray-100"
                >
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <!-- 侧边栏导航菜单 -->
            <nav class="flex-1 p-4 overflow-y-auto">
                <template v-for="navItem in navigationItems" :key="navItem.key">
                    <!-- 有子菜单的项 -->
                    <div v-if="navItem.children && navItem.children.length > 0" class="mb-2">
                        <button 
                            @click="toggleDropdownNav(navItem.key)"
                            :class="[
                                'flex items-center justify-between w-full p-3 text-sm font-medium text-left cursor-pointer transition-all duration-200 rounded-lg border',
                                isNavActive(navItem) || activeDropdownNav === navItem.key 
                                    ? 'bg-blue-50 text-blue-700 border-blue-100 shadow-sm'
                                    : 'bg-white text-gray-700 border-transparent hover:border-blue-100 hover:bg-blue-50 hover:text-blue-700'
                            ]"
                        >
                            <div class="flex items-center gap-3">
                                <i :class="navItem.icon + ' text-base w-5 text-center'"></i>
                                <span class="text-sm">{{ navItem.label }}</span>
                            </div>
                            <i :class="['fas text-xs transition-transform duration-200', activeDropdownNav === navItem.key ? 'fa-chevron-up' : 'fa-chevron-down']"></i>
                        </button>
                        
                        <!-- 手风琴展开的子菜单 -->
                        <div v-show="activeDropdownNav === navItem.key" class="mt-1 pl-4 space-y-1">
                            <button 
                                v-for="child in navItem.children"
                                :key="child.key"
                                @click="handleMobileNav(child.key)"
                                :class="[
                                    'flex items-center gap-3 w-full p-2.5 text-sm font-medium text-left cursor-pointer transition-all duration-200 rounded-lg',
                                    currentActiveNav === child.key 
                                        ? 'text-blue-600 bg-blue-50/50'
                                        : 'text-gray-600 hover:text-blue-600 hover:bg-gray-50'
                                ]"
                            >
                                <i :class="child.icon + ' text-sm w-4 text-center'"></i>
                                <span>{{ child.label }}</span>
                            </button>
                        </div>
                    </div>
                    
                    <!-- 无子菜单的普通项 -->
                    <button 
                        v-else
                        @click="handleMobileNav(navItem.key)"
                        :class="[
                            'flex items-center gap-3 w-full p-3 text-sm font-medium text-left cursor-pointer transition-all duration-200 rounded-lg mb-2 border',
                            currentActiveNav === navItem.key 
                                ? 'bg-blue-50 text-blue-700 border-blue-100 shadow-sm'
                                : 'bg-white text-gray-700 border-transparent hover:border-blue-100 hover:bg-blue-50 hover:text-blue-700'
                        ]"
                    >
                        <i :class="navItem.icon + ' text-base w-5 text-center'"></i>
                        <span class="text-sm">{{ navItem.label }}</span>
                    </button>
                </template>
            </nav>
            
            <!-- 侧边栏底部 - 个人中心 -->
            <div class="p-4 border-t border-gray-200 bg-gray-50 mt-auto">
                <!-- 个人中心标题 -->
                <div class="flex items-center gap-2 px-3 py-2 text-xs font-medium text-gray-500 uppercase tracking-wider">
                    <i class="fas fa-user-cog text-gray-400"></i>
                    <span>个人中心</span>
                </div>

                <!-- 个人资料 -->
                <button 
                    @click="handleMobileNav('profile')"
                    class="flex items-center gap-3 w-full p-3 border-none rounded-lg bg-white text-gray-700 text-sm font-medium text-left cursor-pointer transition-all duration-200 hover:bg-gray-100 mb-2"
                >
                    <i class="fas fa-user-circle text-gray-400 text-base w-5 text-center"></i>
                    <span class="text-sm">个人资料</span>
                </button>
                
                <!-- 修改密码 -->
                <button 
                    @click="handleMobileNav('change-password')"
                    class="flex items-center gap-3 w-full p-3 border-none rounded-lg bg-white text-gray-700 text-sm font-medium text-left cursor-pointer transition-all duration-200 hover:bg-gray-100 mb-2"
                >
                    <i class="fas fa-key text-gray-400 text-base w-5 text-center"></i>
                    <span class="text-sm">修改密码</span>
                </button>
                
                <!-- 退出登录 -->
                <button 
                    @click="handleMobileLogout"
                    class="flex items-center gap-3 w-full p-3 border-none rounded-lg bg-red-50 text-red-600 text-sm font-medium text-left cursor-pointer transition-all duration-200 hover:bg-red-100 hover:text-red-700"
                >
                    <i class="fas fa-sign-out-alt text-base w-5 text-center"></i>
                    <span class="text-sm">退出登录</span>
                </button>
            </div>
        </div>

        <!-- 个人资料弹窗遮罩层 -->
        <div 
            v-if="isProfileModalOpen"
            class="fixed inset-0 bg-black/50 z-[80] backdrop-blur-sm w-full h-full"
            @click="closeProfileModal"
        ></div>

        <!-- 个人资料弹窗 -->
        <div 
            v-if="isProfileModalOpen"
            class="fixed top-0 left-0 right-0 bottom-0 z-[90] flex items-center justify-center p-4 sm:p-6"
        >
            <div 
                :class="[
                    'w-full max-w-2xl mx-auto bg-white rounded-xl shadow-2xl transition-all duration-300 ease-in-out',
                    { 'scale-95 opacity-0': !isProfileModalOpen, 'scale-100 opacity-100': isProfileModalOpen }
                ]"
                @click.stop
            >
                <div class="flex items-center justify-between p-4 sm:p-6 border-b border-gray-200 bg-gradient-to-r from-sky-50 to-blue-50 rounded-t-xl">
                    <h3 class="flex items-center gap-2 sm:gap-3 text-base sm:text-lg font-semibold text-gray-800 m-0">
                        <div class="w-8 h-8 sm:w-10 sm:h-10 bg-sky-100 rounded-full flex items-center justify-center">
                            <i class="fas fa-user-circle text-sky-600 text-sm sm:text-base"></i>
                        </div>
                        <span class="truncate">个人资料</span>
                    </h3>
                    <button 
                        @click="closeProfileModal"
                        class="text-gray-500 hover:text-gray-700 p-2 rounded-lg transition-colors hover:bg-gray-100 min-w-[44px] min-h-[44px] flex items-center justify-center"
                    >
                        <i class="fas fa-times text-base sm:text-lg"></i>
                    </button>
                </div>

                <div class="p-4 sm:p-6 space-y-4">
                    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium text-gray-700 mb-2">
                                <i class="fas fa-user text-gray-400 mr-2"></i>姓名
                            </label>
                            <div class="relative">
                                <input
                                    v-model="profileForm.name"
                                    type="text"
                                    maxlength="100"
                                    class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                    placeholder="请输入姓名"
                                >
                                <i class="fas fa-user absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            </div>
                        </div>

                        <div>
                            <label class="block text-sm font-medium text-gray-700 mb-2">
                                <i class="fas fa-building text-gray-400 mr-2"></i>公司名称
                            </label>
                            <div class="relative">
                                <input
                                    v-model="profileForm.company_name"
                                    type="text"
                                    maxlength="255"
                                    class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                    placeholder="请输入公司名称"
                                >
                                <i class="fas fa-building absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            </div>
                        </div>
                    </div>

                    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium text-gray-700 mb-2">
                                <i class="fas fa-phone text-gray-400 mr-2"></i>联系电话
                            </label>
                            <div class="relative">
                                <input
                                    v-model="profileForm.contact_phone"
                                    type="tel"
                                    maxlength="32"
                                    class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                    placeholder="请输入联系电话"
                                >
                                <i class="fas fa-phone absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            </div>
                        </div>

                        <div>
                            <label class="block text-sm font-medium text-gray-700 mb-2">
                                <i class="fas fa-key text-gray-400 mr-2"></i>账户 Key
                            </label>
                            <div class="relative">
                                <input
                                    v-model="profileForm.account_key"
                                    type="text"
                                    maxlength="16"
                                    class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 pr-12 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                    placeholder="16位大小写字母和数字"
                                >
                                <i class="fas fa-key absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                                <button
                                    type="button"
                                    @click="generateAccountKey('profileForm')"
                                    title="生成账户 Key"
                                    aria-label="生成账户 Key"
                                    class="absolute right-2 top-1/2 -translate-y-1/2 w-8 h-8 rounded-lg text-sky-700 bg-sky-50 hover:bg-sky-100 transition-colors flex items-center justify-center"
                                >
                                    <i class="fas fa-sync-alt text-sm"></i>
                                </button>
                            </div>
                        </div>
                    </div>

                    <p v-if="profileError" class="text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
                        {{ profileError }}
                    </p>
                    <p v-if="profileSuccess" class="text-sm text-emerald-700 bg-emerald-50 border border-emerald-100 rounded-lg px-3 py-2">
                        {{ profileSuccess }}
                    </p>
                </div>

                <div class="flex gap-2 sm:gap-3 p-4 sm:p-5 border-t border-gray-200 bg-gray-50 rounded-b-xl">
                    <button 
                        @click="closeProfileModal"
                        class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 border border-gray-300 rounded-lg text-gray-700 font-medium hover:bg-gray-100 transition-colors text-sm sm:text-base min-h-[44px] flex items-center justify-center gap-1"
                    >
                        <i class="fas fa-times text-sm sm:text-base"></i>
                        取消
                    </button>
                    <button 
                        @click="handleProfileSave"
                        :disabled="!isProfileFormValid || isProfileSaving"
                        class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 bg-sky-600 text-white rounded-lg font-medium hover:bg-sky-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors text-sm sm:text-base min-h-[44px] flex items-center justify-center gap-1"
                    >
                        <i :class="isProfileSaving ? 'fas fa-spinner fa-spin' : 'fas fa-save'" class="text-sm sm:text-base"></i>
                        保存资料
                    </button>
                </div>
            </div>
        </div>

        <!-- 修改密码弹窗遮罩层 -->
        <div 
            v-if="isPasswordModalOpen"
            class="fixed inset-0 bg-black/50 z-[100] backdrop-blur-sm w-full h-full"
            @click="closePasswordModal"
        ></div>
        
        <!-- 修改密码弹窗 -->
        <div 
            v-if="isPasswordModalOpen"
            class="fixed top-0 left-0 right-0 bottom-0 z-[110] flex items-center justify-center p-4 sm:p-6"
        >
            <div 
                :class="[
                    'w-full max-w-md mx-auto bg-white rounded-xl shadow-2xl transition-all duration-300 ease-in-out',
                    { 'scale-95 opacity-0': !isPasswordModalOpen, 'scale-100 opacity-100': isPasswordModalOpen }
                ]"
                @click.stop
            >
            <!-- 弹窗头部 -->
            <div class="flex items-center justify-between p-4 sm:p-6 border-b border-gray-200 bg-gradient-to-r from-blue-50 to-indigo-50 rounded-t-xl">
                <h3 class="flex items-center gap-2 sm:gap-3 text-base sm:text-lg font-semibold text-gray-800 m-0">
                    <div class="w-8 h-8 sm:w-10 sm:h-10 bg-blue-100 rounded-full flex items-center justify-center">
                        <i class="fas fa-key text-blue-600 text-sm sm:text-base"></i>
                    </div>
                    <span class="truncate">修改密码</span>
                </h3>
                <button 
                    @click="closePasswordModal"
                    class="text-gray-500 hover:text-gray-700 p-2 rounded-lg transition-colors hover:bg-gray-100 min-w-[44px] min-h-[44px] flex items-center justify-center"
                >
                    <i class="fas fa-times text-base sm:text-lg"></i>
                </button>
            </div>
            
            <!-- 弹窗内容 - 修改密码表单 -->
            <div class="p-3 sm:p-4">
                <form @submit.prevent class="space-y-2.5 sm:space-y-3">
                    <!-- 当前密码 -->
                    <div>
                        <label class="block text-sm font-medium text-gray-700 mb-1 sm:mb-2">
                            当前密码
                        </label>
                        <div class="relative">
                            <input 
                                v-model="passwordForm.currentPassword"
                                :type="showCurrentPassword ? 'text' : 'password'"
                                class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                placeholder="请输入当前密码"
                                autocomplete="current-password"
                                required
                            >
                            <i class="fas fa-lock absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            <button 
                                type="button"
                                @click="showCurrentPassword = !showCurrentPassword"
                                class="absolute right-2.5 sm:right-3 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1 min-w-[32px] min-h-[32px] flex items-center justify-center"
                            >
                                <i :class="showCurrentPassword ? 'fas fa-eye-slash' : 'fas fa-eye'" class="text-sm sm:text-base"></i>
                            </button>
                        </div>
                    </div>
                    
                    <!-- 新密码 -->
                    <div>
                        <label class="block text-sm font-medium text-gray-700 mb-1 sm:mb-2">
                            新密码
                        </label>
                        <div class="relative">
                            <input 
                                v-model="passwordForm.newPassword"
                                :type="showNewPassword ? 'text' : 'password'"
                                class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                placeholder="请输入新密码（至少6位）"
                                minlength="6"
                                autocomplete="new-password"
                                required
                            >
                            <i class="fas fa-key absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            <button 
                                type="button"
                                @click="showNewPassword = !showNewPassword"
                                class="absolute right-2.5 sm:right-3 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1 min-w-[32px] min-h-[32px] flex items-center justify-center"
                            >
                                <i :class="showNewPassword ? 'fas fa-eye-slash' : 'fas fa-eye'" class="text-sm sm:text-base"></i>
                            </button>
                        </div>
                    </div>
                    
                    <!-- 确认新密码 -->
                    <div>
                        <label class="block text-sm font-medium text-gray-700 mb-1 sm:mb-2">
                            确认新密码
                        </label>
                        <div class="relative">
                            <input 
                                v-model="passwordForm.confirmPassword"
                                :type="showConfirmPassword ? 'text' : 'password'"
                                class="w-full px-3 sm:px-4 py-2.5 sm:py-3 pl-9 sm:pl-10 border border-gray-300 rounded-lg transition-colors text-sm sm:text-base focus:outline-none focus:ring-0 focus:border-gray-300"
                                placeholder="请再次输入新密码"
                                minlength="6"
                                autocomplete="new-password"
                                required
                            >
                            <i class="fas fa-check-circle absolute left-2.5 sm:left-3 top-1/2 transform -translate-y-1/2 text-gray-400 text-sm sm:text-base"></i>
                            <button 
                                type="button"
                                @click="showConfirmPassword = !showConfirmPassword"
                                class="absolute right-2.5 sm:right-3 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1 min-w-[32px] min-h-[32px] flex items-center justify-center"
                            >
                                <i :class="showConfirmPassword ? 'fas fa-eye-slash' : 'fas fa-eye'" class="text-sm sm:text-base"></i>
                            </button>
                        </div>
                    </div>
                </form>
            </div>
            
            <!-- 弹窗底部按钮 -->
            <div class="flex gap-2 sm:gap-3 p-3 sm:p-4 border-t border-gray-200 bg-gray-50 rounded-b-xl">
                <button 
                    @click="closePasswordModal"
                    class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 border border-gray-300 rounded-lg text-gray-700 font-medium hover:bg-gray-100 transition-colors text-sm sm:text-base min-h-[44px] flex items-center justify-center gap-1"
                >
                    <i class="fas fa-times text-sm sm:text-base"></i>
                    取消
                </button>
                <button 
                    @click="handlePasswordChange"
                    :disabled="!isPasswordFormValid"
                    class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed transition-colors text-sm sm:text-base min-h-[44px] flex items-center justify-center gap-1"
                >
                    <i class="fas fa-check text-sm sm:text-base"></i>
                    确认修改
                </button>
    </div>
        </div>
        </div>
        
        <!-- 退出登录确认对话框 -->
        <div 
            v-if="isLogoutModalOpen"
            class="fixed inset-0 bg-black/50 z-[120] backdrop-blur-sm w-full h-full"
            @click="closeLogoutModal"
        ></div>
        
        <div 
            v-if="isLogoutModalOpen"
            class="fixed top-0 left-0 right-0 bottom-0 z-[130] flex items-center justify-center p-4 sm:p-6"
        >
            <div 
                class="w-full max-w-sm mx-auto bg-white rounded-xl shadow-2xl transition-all duration-300 ease-in-out"
                @click.stop
            >
                <!-- 对话框头部 -->
                <div class="flex items-center justify-center p-4 sm:p-5 border-b border-gray-200 bg-gradient-to-r from-red-50 to-orange-50 rounded-t-xl">
                    <div class="w-12 h-12 bg-red-100 rounded-full flex items-center justify-center">
                        <i class="fas fa-sign-out-alt text-red-600 text-lg"></i>
                    </div>
                </div>
                
                <!-- 对话框内容 -->
                <div class="p-4 sm:p-5 text-center">
                    <h3 class="text-base sm:text-lg font-semibold text-gray-800 mb-2">确认退出登录</h3>
                    <p class="text-sm text-gray-600">退出后需要重新登录才能使用系统</p>
                </div>
                
                <!-- 对话框底部按钮 -->
                <div class="flex gap-2 sm:gap-3 p-4 sm:p-5 border-t border-gray-200 bg-gray-50 rounded-b-xl">
                    <button 
                        @click="closeLogoutModal"
                        class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 border border-gray-300 rounded-lg text-gray-700 font-medium hover:bg-gray-100 transition-colors text-sm sm:text-base flex items-center justify-center gap-1"
                    >
                        <i class="fas fa-times text-sm sm:text-base"></i>
                        取消
                    </button>
                    <button 
                        @click="handleLogout"
                        class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 bg-red-600 text-white rounded-lg font-medium hover:bg-red-700 transition-colors text-sm sm:text-base flex items-center justify-center gap-1"
                    >
                        <i class="fas fa-sign-out-alt text-sm sm:text-base"></i>
                        确认退出
                    </button>
                </div>
            </div>
        </div>
    `,
    data() {
        // 安全读取 Storage 的辅助机制，防止隐身模式或权限限制下引发全局组件崩溃
        const safeGetStorage = (storage, key) => {
            try { return storage.getItem(key); } catch (e) { return null; }
        };
        const safeSetStorage = (storage, key, value) => {
            try { storage.setItem(key, value); } catch (e) {}
        };
        const safeRemoveStorage = (storage, key) => {
            try { storage.removeItem(key); } catch (e) {}
        };

        // 先从localStorage获取用户信息，避免重新请求导致的闪烁
        let parsedCachedUserInfo = null;
        const cachedUserInfo = safeGetStorage(localStorage, 'user_info');
        if (cachedUserInfo) {
            try {
                parsedCachedUserInfo = JSON.parse(cachedUserInfo);
            } catch (e) {
                console.warn('[Header] 解析缓存用户信息失败，使用空值:', e);
                safeRemoveStorage(localStorage, 'user_info');
                parsedCachedUserInfo = null;
            }
        }
        const normalizedCachedUserInfo = parsedCachedUserInfo ? {
            ...parsedCachedUserInfo,
            userType: parsedCachedUserInfo.userType || parsedCachedUserInfo.permission,
            permission: parsedCachedUserInfo.permission || parsedCachedUserInfo.userType,
            user_id: parsedCachedUserInfo.user_id ?? parsedCachedUserInfo.id
        } : null;
        
        // 根据用户类型初始化导航项（修改密码和退出登录已移至个人中心下拉菜单）
        const baseNavigationItems = [
            {
                key: 'overview',
                label: '采集控制台',
                icon: 'fas fa-satellite-dish'
            },
            {
                key: 'xiaohongshu-data',
                label: '小红书数据',
                icon: 'fas fa-database'
            }
        ];
        const buildNavigationItems = (userInfo) => {
            const permission = userInfo?.permission || userInfo?.userType || '';
            const items = [...baseNavigationItems];
            if (permission === '管理员' || permission === '经理') {
                items.push({
                    key: 'user-management',
                    label: '用户管理',
                    icon: 'fas fa-users-cog'
                });
            }
            return items;
        };
        
        // 生成或获取设备标识
        // 使用 localStorage 存储设备基础ID，使用 sessionStorage 区分标签页
        let baseDeviceId = safeGetStorage(localStorage, 'device_connection_id');
        if (!baseDeviceId) {
            baseDeviceId = 'device_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
            safeSetStorage(localStorage, 'device_connection_id', baseDeviceId);
        }
        
        // 获取或生成当前标签页的唯一标识
        let tabId = safeGetStorage(sessionStorage, 'tab_connection_id');
        if (!tabId) {
            tabId = 'tab_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
            safeSetStorage(sessionStorage, 'tab_connection_id', tabId);
        }
        
        // 组合成完整的连接ID：基础设备ID + 标签页ID
        const connectionId = baseDeviceId + '_' + tabId;
        
        return {
            currentActiveNav: 'overview',
            activeDropdownNav: null, // 当前展开的子菜单（PC端）或手风琴（移动端）
            userDisplayInfo: normalizedCachedUserInfo || {
                username: '用户',
                userType: '普通用户'
            },
            profileForm: {
                name: normalizedCachedUserInfo?.name || '',
                company_name: normalizedCachedUserInfo?.company_name || '',
                contact_phone: normalizedCachedUserInfo?.contact_phone || '',
                account_key: normalizedCachedUserInfo?.account_key || ''
            },
            navigationItems: buildNavigationItems(normalizedCachedUserInfo),
            // 窗口宽度，用于控制菜单显示
            windowWidth: window.innerWidth,
            // 移动端菜单状态管理
            isMobileMenuOpen: false,
            isMenuInitialized: true, // 初始化为true，确保菜单按钮立即显示
            // 个人资料弹窗状态管理
            isProfileModalOpen: false,
            isProfileSaving: false,
            profileError: '',
            profileSuccess: '',
            // 修改密码弹窗状态管理
            isPasswordModalOpen: false,
            passwordForm: {
                currentPassword: '',
                newPassword: '',
                confirmPassword: ''
            },
            showCurrentPassword: false,
            showNewPassword: false,
            showConfirmPassword: false,
            passwordError: '',
            passwordSuccess: '',
            // 退出登录确认对话框
            isLogoutModalOpen: false,
            // 用户下拉菜单状态
            isUserDropdownOpen: false,
            // SSE连接
            sseAbortController: null,
            sseManualClose: false,
            // 设备连接标识
            connectionId: connectionId,
            sseReconnectAttempts: 0,
            sseMaxReconnectAttempts: 5,
            sseReconnectTimer: null,
        };
    },
    mounted() {
        // 立即获取当前窗口宽度，确保初始值正确
        this.handleResize();
        
        // 添加窗口大小监听
        window.addEventListener('resize', this.handleResize);
        
        // 添加键盘事件监听
        document.addEventListener('keydown', this.handleKeydown);
        
        // 添加点击外部关闭下拉菜单监听
        document.addEventListener('click', this.handleClickOutside);
        
        // 根据当前URL设置正确的激活导航项
        this.setActiveNavByUrl();
        
        // 获取用户信息并根据权限过滤导航项
        this.fetchUserInfo();
        
        // 建立SSE连接以接收实时通知
        this.connectSSE();
        
        // 不再直接设置初始化完成，而是在fetchUserInfo中根据结果设置
    },
    beforeUnmount() {
        // 清理窗口大小监听
        window.removeEventListener('resize', this.handleResize);
        // 清理键盘事件监听
        document.removeEventListener('keydown', this.handleKeydown);
        // 清理点击外部监听
        document.removeEventListener('click', this.handleClickOutside);
        // 确保恢复背景滚动
        document.body.style.overflow = '';
        // 关闭所有弹窗
        this.isProfileModalOpen = false;
        this.isPasswordModalOpen = false;
        this.isLogoutModalOpen = false;
        this.isMobileMenuOpen = false;
        this.isUserDropdownOpen = false;
        // 关闭SSE连接
        this.disconnectSSE();
    },
    computed: {
        userDisplayName() {
            return this.userDisplayInfo.name || this.userDisplayInfo.username || '用户';
        },
        // 是否显示移动端菜单（小于1280px）
        isMobileView() {
            // 确保windowWidth存在且为数字，默认为移动端视图
            const width = typeof this.windowWidth === 'number' ? this.windowWidth : 0;
            return width < 1280;
        },
        // 是否显示桌面端菜单（1280px及以上）
        isDesktopView() {
            // 确保windowWidth存在且为数字，默认为桌面端视图
            const width = typeof this.windowWidth === 'number' ? this.windowWidth : 1280;
            return width >= 1280;
        },
        // 验证密码表单是否有效
        isPasswordFormValid() {
            return this.passwordForm.currentPassword && 
                   this.passwordForm.newPassword && 
                   this.passwordForm.confirmPassword &&
                   this.passwordForm.newPassword === this.passwordForm.confirmPassword &&
                   this.passwordForm.newPassword.length >= 6;
        },
        isProfileFormValid() {
            return !!(this.profileForm.name && this.profileForm.name.trim());
        }
    },
    methods: {
        buildNavigationItems(userInfo) {
            const permission = userInfo?.permission || userInfo?.userType || '';
            const items = [
                {
                    key: 'overview',
                    label: '采集控制台',
                    icon: 'fas fa-satellite-dish'
                },
                {
                    key: 'xiaohongshu-data',
                    label: '小红书数据',
                    icon: 'fas fa-database'
                }
            ];
            if (permission === '管理员' || permission === '经理') {
                items.push({
                    key: 'user-management',
                    label: '用户管理',
                    icon: 'fas fa-users-cog'
                });
            }
            return items;
        },
        // 判断导航项是否激活（包含子项被激活的情况）
        isNavActive(navItem) {
            if (this.currentActiveNav === navItem.key) return true;
            if (navItem.children) {
                return navItem.children.some(child => child.key === this.currentActiveNav);
            }
            return false;
        },
        // 切换下拉导航菜单（网络营销等）
        toggleDropdownNav(key) {
            if (this.activeDropdownNav === key) {
                this.activeDropdownNav = null;
            } else {
                this.activeDropdownNav = key;
            }
        },
        // 切换用户下拉菜单
        toggleUserDropdown() {
            this.isUserDropdownOpen = !this.isUserDropdownOpen;
        },
        // 关闭用户下拉菜单
        closeUserDropdown() {
            this.isUserDropdownOpen = false;
        },
        normalizeUserInfo(userInfo) {
            return {
                ...userInfo,
                userType: userInfo.userType || userInfo.permission,
                permission: userInfo.permission || userInfo.userType,
                user_id: userInfo.user_id ?? userInfo.id
            };
        },
        buildPersistedUserInfo(userInfo) {
            if (!userInfo || typeof userInfo !== 'object') {
                return userInfo;
            }
            const { account_key, ...persistedUserInfo } = userInfo;
            return persistedUserInfo;
        },
        applyUserInfo(userInfo) {
            const normalizedUserInfo = this.normalizeUserInfo(userInfo);
            const persistedUserInfo = this.buildPersistedUserInfo(normalizedUserInfo);
            this.userDisplayInfo = normalizedUserInfo;
            this.navigationItems = this.buildNavigationItems(normalizedUserInfo);
            localStorage.setItem('user_info', JSON.stringify(persistedUserInfo));
            if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
                let userInfoUpdatedEvent = null;
                if (typeof CustomEvent === 'function') {
                    userInfoUpdatedEvent = new CustomEvent('app:user-info-updated', {
                        detail: normalizedUserInfo
                    });
                } else if (typeof Event === 'function') {
                    userInfoUpdatedEvent = new Event('app:user-info-updated');
                    userInfoUpdatedEvent.detail = normalizedUserInfo;
                }
                if (userInfoUpdatedEvent) {
                    window.dispatchEvent(userInfoUpdatedEvent);
                }
            }
            this.syncProfileFormFromUserInfo(normalizedUserInfo);
            return normalizedUserInfo;
        },
        syncProfileFormFromUserInfo(userInfo = this.userDisplayInfo) {
            this.profileForm = {
                name: userInfo?.name || '',
                company_name: userInfo?.company_name || '',
                contact_phone: userInfo?.contact_phone || '',
                account_key: userInfo?.account_key || ''
            };
        },
        updateBodyScrollLock() {
            document.body.style.overflow = (
                this.isProfileModalOpen ||
                this.isPasswordModalOpen ||
                this.isLogoutModalOpen
            ) ? 'hidden' : '';
        },
        // 点击外部关闭下拉菜单
        handleClickOutside(event) {
            // 由于所有带有下拉菜单的组件内部都使用了 @click.stop 阻止冒泡
            // 因此任何能冒泡到 document 上的点击事件，必然是点击在下拉菜单外部的
            if (this.isDesktopView) {
                this.isUserDropdownOpen = false;
                this.activeDropdownNav = null;
            }
        },
        // 处理下拉菜单项点击
        handleDropdownItem(action) {
            this.isUserDropdownOpen = false;
            if (action === 'profile') {
                this.openProfileModal();
            } else if (action === 'change-password') {
                this.openPasswordModal();
            } else if (action === 'logout') {
                this.confirmLogout();
            }
        },
        // 处理窗口大小变化
        handleResize() {
            // 确保window.innerWidth存在且为数字
            const width = typeof window !== 'undefined' && window.innerWidth ? window.innerWidth : 1280;
            const wasMobile = this.windowWidth < 1280;
            this.windowWidth = width;
            const isMobile = this.windowWidth < 1280;
            
            // 如果发生跨端切换，重置所有菜单状态
            if (wasMobile !== isMobile) {
                this.isMobileMenuOpen = false;
                this.isUserDropdownOpen = false;
                this.activeDropdownNav = null;
            }
        },
        // 根据URL设置激活的导航项
        setActiveNavByUrl() {
            const pathname = window.location.pathname;

            if (pathname.endsWith('/') || pathname.endsWith('index.html')) {
                this.currentActiveNav = 'xiaohongshu-data';
            } else if (pathname.endsWith('user-management') || pathname.endsWith('user-management.html')) {
                this.currentActiveNav = 'user-management';
            } else if (pathname.endsWith('MediaCrawle') || pathname.endsWith('MediaCrawle.html')) {
                this.currentActiveNav = 'overview';
            }
        },
        setActiveNav(nav) {
            // 点击导航项时关闭可能处于展开状态的下拉菜单
            this.activeDropdownNav = null;
            this.isUserDropdownOpen = false;
            
            // 如果点击的是修改密码，打开弹窗而不是导航
            if (nav === 'change-password') {
                this.openPasswordModal();
                return;
            }
            
            // 如果点击的是企业数据，跳转到对应的页面
            if (nav === 'xiaohongshu-data') {
                window.location.href = '/index.html';
                return;
            }

            // 如果点击的是数据统计，跳转到首页
            if (nav === 'overview') {
                window.location.href = '/MediaCrawle.html';
                return;
            }

            if (nav === 'user-management') {
                window.location.href = '/user-management';
                return;
            }
            
            this.currentActiveNav = nav;
            
            // 根据导航项显示不同的toast提示
            const navItem = this.navigationItems.find(item => item.key === nav);
            if (navItem) {
                this.$toast.info(`已切换到${navItem.label}页面`);
            }
        },

        // 移动端菜单控制
        toggleMobileMenu() {
            this.isMobileMenuOpen = !this.isMobileMenuOpen;
        },
        closeMobileMenu() {
            this.isMobileMenuOpen = false;
        },
        // 移动端导航处理
        handleMobileNav(nav) {
            // 如果点击的是个人资料或修改密码，打开弹窗而不是导航
            if (nav === 'profile') {
                this.openProfileModal();
                this.closeMobileMenu();
                return;
            }

            if (nav === 'change-password') {
                this.openPasswordModal();
                this.closeMobileMenu();
                return;
            }
            
            this.setActiveNav(nav);
            this.closeMobileMenu();
        },
        // 移动端退出登录处理
        handleMobileLogout() {
            this.closeMobileMenu();
            this.confirmLogout();
        },
        openProfileModal() {
            this.syncProfileFormFromUserInfo();
            this.profileError = '';
            this.profileSuccess = '';
            this.isProfileSaving = false;
            this.isProfileModalOpen = true;
            this.updateBodyScrollLock();
            this.$toast.info('可在此维护个人资料');
        },
        closeProfileModal() {
            this.isProfileModalOpen = false;
            this.isProfileSaving = false;
            this.profileError = '';
            this.profileSuccess = '';
            this.syncProfileFormFromUserInfo();
            this.updateBodyScrollLock();
        },
        generateAccountKey(formKey) {
            const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
            const randomBytes = new Uint8Array(16);
            if (typeof crypto === 'undefined' || typeof crypto.getRandomValues !== 'function') {
                this.$toast.error('当前浏览器不支持生成账户 Key');
                return;
            }
            crypto.getRandomValues(randomBytes);
            this[formKey].account_key = Array.from(randomBytes, (byte) => chars[byte % chars.length]).join('');
            this.$toast.success('已生成新的账户 Key');
        },
        clearAuthAndRedirectToLogin() {
            try {
                if (typeof this.disconnectSSE === 'function') {
                    this.disconnectSSE();
                }
            } catch (e) {}
            try {
                localStorage.removeItem('user_info');
            } catch (e) {}
            window.location.href = '/login';
        },
        async handleProfileSave() {
            if (!this.isProfileFormValid) {
                this.profileError = '姓名不能为空';
                this.profileSuccess = '';
                this.$toast.error('姓名不能为空');
                return;
            }

            try {
                this.isProfileSaving = true;
                this.profileError = '';
                this.profileSuccess = '';
                this.$toast.info('正在保存个人资料...');

                const response = await fetch('/api/header/profile', {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        name: this.profileForm.name,
                        company_name: this.profileForm.company_name,
                        contact_phone: this.profileForm.contact_phone,
                        account_key: this.profileForm.account_key
                    })
                });

                if (!response.ok) {
                    const errorData = await response.json().catch(() => ({ detail: '网络错误或服务器异常' }));
                    const errorMessage = errorData.message || errorData.detail || '个人资料保存失败';
                    if (response.status === 401 || response.status === 403) {
                        this.clearAuthAndRedirectToLogin();
                    }
                    throw new Error(errorMessage);
                }

                const result = await response.json();
                this.applyUserInfo(result);
                this.profileSuccess = '个人资料已保存';
                this.$toast.success('个人资料已保存');

                setTimeout(() => {
                    this.isProfileModalOpen = false;
                    this.profileSuccess = '';
                    this.updateBodyScrollLock();
                }, 500);
            } catch (error) {
                console.error('个人资料保存失败:', error);
                this.profileError = error.message || '个人资料保存失败，请稍后重试';
                this.profileSuccess = '';
                this.$toast.error(this.profileError);
            } finally {
                this.isProfileSaving = false;
            }
        },
        // 修改密码弹窗控制
        openPasswordModal() {
            this.isPasswordModalOpen = true;
            this.passwordError = '';
            this.passwordSuccess = '';
            this.updateBodyScrollLock();
            // 显示提示
            this.$toast.info('请输入密码信息进行修改');
        },
        closePasswordModal() {
            this.isPasswordModalOpen = false;
            // 重置表单
            this.passwordForm = {
                currentPassword: '',
                newPassword: '',
                confirmPassword: ''
            };
            this.passwordError = '';
            this.passwordSuccess = '';
            this.updateBodyScrollLock();
        },
        // 获取用户信息
        async fetchUserInfo() {
            try {
                const response = await fetch('/api/header/user-info', {
                    method: 'GET',
                    headers: {
                        'Content-Type': 'application/json'
                    }
                });

                if (!response.ok) {
                    // 仅在 401/403 明确鉴权失败时踢出用户
                    if (response.status === 401 || response.status === 403) {
                        this.clearAuthAndRedirectToLogin();
                    } else {
                        console.warn(`[Header] 获取用户信息失败 (HTTP ${response.status})，降级使用缓存信息维持体验`);
                        this.isMenuInitialized = true;
                    }
                    return;
                }

                const userInfo = await response.json();
                const currentUserType = this.userDisplayInfo.userType;

                const normalizedUserInfo = this.applyUserInfo(userInfo);

                // 如果用户类型发生变化，重新加载页面以更新导航项
                if (normalizedUserInfo.userType !== currentUserType) {
                    window.location.reload();
                }
                
                // 无论如何，设置菜单初始化完成
                this.isMenuInitialized = true;
            } catch (error) {
                console.error('获取用户信息失败:', error);
                // 发生错误时设置菜单初始化完成，避免UI完全无法显示
                this.isMenuInitialized = true;
                // 网络错误等情况下不强制跳转，仅在控制台记录
                // 用户可以继续使用缓存的信息
            }
        },



        // 处理密码修改
        async handlePasswordChange() {
            if (!this.isPasswordFormValid) {
                this.passwordError = '请填写完整的密码信息并确保两次输入的新密码一致';
                this.$toast.error('请填写完整的密码信息并确保两次输入的新密码一致');
                return;
            }

            try {
                // 显示加载提示
                this.$toast.info('正在修改密码...');
                
                const response = await fetch('/api/header/change-password', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        current_password: this.passwordForm.currentPassword,
                        new_password: this.passwordForm.newPassword,
                        confirm_password: this.passwordForm.confirmPassword,
                        connection_id: this.connectionId
                    })
                });

                if (!response.ok) {
                    const result = await response.json().catch(() => ({ detail: '网络错误或服务器异常' }));
                    const errorMessage = result.detail || '密码修改失败';
                    if (response.status === 401 || response.status === 403) {
                        this.clearAuthAndRedirectToLogin();
                    }
                    throw new Error(errorMessage);
                }
                
                const result = await response.json();

                this.passwordSuccess = '密码修改成功！';
                this.passwordError = '';
                
                // 显示成功toast
                this.$toast.success('密码修改成功！登录态已自动续期');
                
                // 1秒后关闭弹窗
                setTimeout(() => {
                    this.isPasswordModalOpen = false;
                    // 重置表单
                    this.passwordForm = {
                        currentPassword: '',
                        newPassword: '',
                        confirmPassword: ''
                    };
                    this.passwordError = '';
                    this.passwordSuccess = '';
                    this.updateBodyScrollLock();
                }, 1000);
                
            } catch (error) {
                console.error('密码修改失败:', error);
                this.passwordError = error.message || '密码修改失败，请稍后重试';
                this.$toast.error(this.passwordError);
            }
        },
        // 键盘事件处理
        handleKeydown(event) {
            // ESC键关闭弹窗或下拉菜单
            if (event.key === 'Escape') {
                if (this.isProfileModalOpen) {
                    this.closeProfileModal();
                } else if (this.isPasswordModalOpen) {
                    this.closePasswordModal();
                } else if (this.isLogoutModalOpen) {
                    this.closeLogoutModal();
                } else if (this.isUserDropdownOpen) {
                    this.isUserDropdownOpen = false;
                }
            }
        },
        // 退出登录确认对话框控制
        confirmLogout() {
            this.isLogoutModalOpen = true;
            this.updateBodyScrollLock();
            // 显示提示
            this.$toast.warning('请确认是否退出登录');
        },
        closeLogoutModal() {
            this.isLogoutModalOpen = false;
            this.updateBodyScrollLock();
        },
        // 确认退出登录
        async handleLogout() {
            try {
                await fetch('/api/login/logout', {
                    method: 'POST'
                }).catch(() => {});
            } finally {
                try {
                    this.disconnectSSE();
                } catch (e) {}
                localStorage.removeItem('user_info');
                this.isLogoutModalOpen = false;
                this.updateBodyScrollLock();
                window.location.href = '/login';
            }
        },
        
        // 清理提示文案中的括号内容
        cleanSseMessage(raw) {
            const msg = (raw || '').replace(/（.*?）/g, '').replace(/\(.*?\)/g, '').trim();
            return msg.replace(/，\s*$/, '').replace(/。\s*$/, '').trim();
        },
        
        // 统一的 SSE 弹窗提醒
        showSseDialog({ title, message, confirmText = '确认', iconClass = 'fas fa-sign-out-alt text-red-600 text-lg', onConfirm }) {
            // 基础 HTML 实体转义后备方案（防止 xss-protection 加载失败时的漏洞）
            const fallbackEscape = (str) => {
                if (typeof str !== 'string') return str;
                return str.replace(/[&<>'"]/g, tag => ({
                    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
                }[tag]));
            };
            
            // 使用 XSS 防护工具过滤动态内容，并绑定兜底机制
            const safeTitle = window.XSSProtection ? window.XSSProtection.escapeHtml(title) : fallbackEscape(title);
            const safeMessage = window.XSSProtection ? window.XSSProtection.escapeHtml(message) : fallbackEscape(message);
            const safeConfirmText = window.XSSProtection ? window.XSSProtection.escapeHtml(confirmText) : fallbackEscape(confirmText);
            
            // 移除已有弹窗
            const existed = document.getElementById('sse-dialog-overlay');
            if (existed) existed.remove();
            
            const overlay = document.createElement('div');
            overlay.id = 'sse-dialog-overlay';
            overlay.className = 'fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4';
            overlay.innerHTML = `
                <div class="w-full max-w-sm mx-auto bg-white rounded-xl shadow-2xl transition-all duration-300 ease-in-out">
                    <div class="flex items-center justify-center p-4 sm:p-5 border-b border-gray-200 bg-gradient-to-r from-red-50 to-orange-50 rounded-t-xl">
                        <div class="w-12 h-12 bg-red-100 rounded-full flex items-center justify-center">
                            <i class="${iconClass}"></i>
                        </div>
                    </div>
                    <div class="p-4 sm:p-5 text-center">
                        <h3 class="text-base sm:text-lg font-semibold text-gray-800 mb-2">${safeTitle}</h3>
                        <p class="text-sm text-gray-600">${safeMessage}</p>
                    </div>
                    <div class="flex gap-2 sm:gap-3 p-4 sm:p-5 border-t border-gray-200 bg-gray-50 rounded-b-xl">
                        <button id="sse-dialog-confirm" class="flex-1 px-3 sm:px-4 py-2.5 sm:py-3 bg-red-600 text-white rounded-lg font-medium hover:bg-red-700 transition-colors text-sm sm:text-base flex items-center justify-center gap-1">
                            <i class="fas fa-sign-out-alt text-sm sm:text-base"></i> ${safeConfirmText}
                        </button>
                    </div>
                </div>
            `;
            document.body.appendChild(overlay);
            document.body.style.overflow = 'hidden';
            
            const cleanup = () => {
                overlay.remove();
                this.updateBodyScrollLock();
            };
            overlay.querySelector('#sse-dialog-confirm').onclick = () => {
                cleanup();
                if (typeof onConfirm === 'function') {
                    onConfirm();
                }
            };
        },
        
        handleSSEMessage(data) {
            if (data.type === 'session_kicked') {
                const msg = this.cleanSseMessage(data.message || '当前账号已在其他设备使用，本设备已自动退出。');
                this.showSseDialog({
                    title: '账号已下线',
                    message: msg,
                    confirmText: '重新登录',
                    onConfirm: () => {
                        this.clearAuthAndRedirectToLogin();
                    }
                });
            }

            if (data.type === 'token_expired') {
                const msg = this.cleanSseMessage(data.message || '检测到您刚刚修改了密码，请重新登录以继续使用。');
                this.showSseDialog({
                    title: '密码已修改',
                    message: msg,
                    confirmText: '重新登录',
                    onConfirm: () => {
                        this.clearAuthAndRedirectToLogin();
                    }
                });
            }

            if (data.type === 'password_reset') {
                const msg = this.cleanSseMessage(data.message || '管理员已重置您的密码，请使用新密码重新登录。');
                this.showSseDialog({
                    title: '密码已重置',
                    message: msg,
                    confirmText: '重新登录',
                    onConfirm: () => {
                        this.clearAuthAndRedirectToLogin();
                    }
                });
            }

            if (data.type === 'account_deleted') {
                const msg = this.cleanSseMessage(data.message || '您的账户已被管理员停用，如有疑问请联系管理员。');
                this.showSseDialog({
                    title: '账户已停用',
                    message: msg,
                    confirmText: '重新登录',
                    onConfirm: () => {
                        this.clearAuthAndRedirectToLogin();
                    }
                });
            }

            if (data.type === 'user_updated') {
                const msg = this.cleanSseMessage(data.message || '您的账户信息已被更新。');
                if (this.$toast && this.$toast.info) {
                    this.$toast.info(msg);
                }
                this.showSseDialog({
                    title: '信息已更新',
                    message: msg,
                    confirmText: '重新登录',
                    iconClass: 'fas fa-sign-out-alt text-red-600 text-lg',
                    onConfirm: () => {
                        this.clearAuthAndRedirectToLogin();
                    }
                });
            }
        },

        processSSEChunk(chunk) {
            const dataLines = chunk
                .split('\n')
                .filter(line => line.startsWith('data:'))
                .map(line => line.slice(5).trim());

            if (!dataLines.length) {
                return;
            }

            try {
                const data = JSON.parse(dataLines.join('\n'));
                this.handleSSEMessage(data);
            } catch (error) {
                console.error('处理SSE消息失败:', error);
            }
        },

        scheduleSSERetry() {
            if (this.sseReconnectTimer) {
                clearTimeout(this.sseReconnectTimer);
                this.sseReconnectTimer = null;
            }

            if (this.sseReconnectAttempts >= this.sseMaxReconnectAttempts) {
                console.warn('SSE重连次数超过限制，停止重连');
                return;
            }

            this.sseReconnectAttempts++;
            const delay = Math.min(2000 * Math.pow(2, this.sseReconnectAttempts - 1), 32000);

            console.log(`SSE将在 ${delay / 1000} 秒后进行第 ${this.sseReconnectAttempts} 次重连`);
            this.sseReconnectTimer = setTimeout(() => {
                this.connectSSE();
            }, delay);
        },

        // 建立SSE连接
        async connectSSE() {
            try {
                this.disconnectSSE(false);
                this.sseManualClose = false;
                this.sseAbortController = new AbortController();

                const response = await fetch(`/api/notify/stream?connection_id=${encodeURIComponent(this.connectionId)}`, {
                    method: 'GET',
                    headers: {
                        'Accept': 'text/event-stream'
                    },
                    cache: 'no-store',
                    signal: this.sseAbortController.signal
                });

                if (!response.ok) {
                    if (response.status === 401 || response.status === 403) {
                        this.clearAuthAndRedirectToLogin();
                        return;
                    }
                    throw new Error(`SSE连接失败: HTTP ${response.status}`);
                }

                if (!response.body) {
                    throw new Error('浏览器不支持流式响应');
                }

                this.sseReconnectAttempts = 0;

                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';

                while (true) {
                    const { value, done } = await reader.read();
                    if (done) {
                        throw new Error('SSE连接已关闭');
                    }

                    buffer += decoder.decode(value, { stream: true });
                    const chunks = buffer.split('\n\n');
                    buffer = chunks.pop() || '';

                    chunks.forEach(chunk => this.processSSEChunk(chunk));
                }
            } catch (error) {
                if (error && error.name === 'AbortError') {
                    return;
                }
                console.error('建立SSE连接失败:', error);
                if (!this.sseManualClose) {
                    this.scheduleSSERetry();
                }
            }
        },

        // 断开SSE连接
        disconnectSSE(resetRetryCounter = true) {
            this.sseManualClose = true;
            if (this.sseReconnectTimer) {
                clearTimeout(this.sseReconnectTimer);
                this.sseReconnectTimer = null;
            }
            if (this.sseAbortController) {
                this.sseAbortController.abort();
                this.sseAbortController = null;
            }
            if (resetRetryCounter) {
                this.sseReconnectAttempts = 0;
            }
        }
    }
};
