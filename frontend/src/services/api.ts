import axios from 'axios';
export const api=axios.create({baseURL:import.meta.env.VITE_API_URL||'http://127.0.0.1:8000',timeout:120000});
export type Doc={id:string;filename:string;file_type:string;uploaded_at:string;chunks:number};
